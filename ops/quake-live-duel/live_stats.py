"""Private Quake Live Duel statistics. Never uses packets to set official places."""
from argparse import ArgumentParser
from contextlib import closing
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time
from uuid import UUID

MAX_PACKET = 65536
DUEL = "DUEL"
FIELDS = {"SCORE": "frags", "KILLS": "kills", "DEATHS": "deaths", "PLAY_TIME": "play_seconds"}
WEAPON_NAMES = {
    "GAUNTLET", "MACHINEGUN", "SHOTGUN", "GRENADE", "ROCKET", "LIGHTNING",
    "RAILGUN", "PLASMA", "BFG", "NAILGUN", "PROXMINE", "CHAINGUN", "HMG"
}
EVENTS = {"MATCH_STARTED", "MATCH_REPORT", "PLAYER_DEATH", "PLAYER_STATS"}
SPECTATOR = (3, "SPECTATOR")
FREE = (0, "FREE")
CLEAN = (False, 0)
SCHEMA = """
CREATE TABLE IF NOT EXISTS matches(
  guid TEXT PRIMARY KEY, started INTEGER NOT NULL, map TEXT NOT NULL,
  active_roster TEXT NOT NULL, fraglimit INTEGER, timelimit INTEGER,
  end_at INTEGER, aborted INTEGER CHECK(aborted IN(0,1)),
  report_conflict INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, guid TEXT NOT NULL REFERENCES matches(guid),
  time INTEGER NOT NULL, kind TEXT NOT NULL, digest TEXT NOT NULL UNIQUE,
  raw TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_match ON events(guid,kind);
"""

def _sid(value):
    return value if isinstance(value, str) and re.fullmatch(r"7656[0-9]{13}", value) else None


def _guid(value):
    try:
        uid = UUID(value)
    except (ValueError, TypeError, AttributeError):
        return None
    return str(uid) if uid.int else None


def _int(value, floor=0):
    return value if type(value) is int and floor <= value <= 2147483647 else None


def _map(value):
    return value.lower() if isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",value) else None


def _is_duel(row):
    return (isinstance(row.get("GAME_TYPE"),str) and row["GAME_TYPE"].upper() == DUEL
            and row.get("TRAINING",0) in CLEAN and row.get("INSTAGIB",0) in CLEAN
            and row.get("INFECTED",0) in CLEAN and row.get("QUADHOG",0) in CLEAN)


def private_connection(path):
    path=Path(path).absolute()
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if stat.S_IMODE(path.parent.stat().st_mode) & 0o077:
        raise ValueError("Stats directory must not be accessible by other users")
    fd=os.open(path,os.O_CREAT|os.O_RDONLY|os.O_NOFOLLOW,0o600)
    try:
        if stat.S_IMODE(os.fstat(fd).st_mode) & 0o077:
            raise ValueError("Stats database must not be accessible by other users")
    finally:
        os.close(fd)
    db=sqlite3.connect(path,timeout=4)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    return db


def ingest(db, packet, now=None):
    """Transactional append. Reject malformed/out-of-scope packets, retain raw Duel privately."""
    if len(packet)>MAX_PACKET:
        return False
    try:
        envelope=json.loads(packet,parse_constant=lambda _:None)
    except (UnicodeError,ValueError,RecursionError):
        return False
    if not isinstance(envelope,dict):
        return False
    kind=envelope.get("TYPE")
    row=envelope.get("DATA")
    if not isinstance(kind,str) or kind not in EVENTS or not isinstance(row,dict) or not (guid:=_guid(row.get("MATCH_GUID"))):
        return False
    now=int(time.time()) if now is None else int(now)
    try:
        raw=json.dumps({"TYPE":kind,"DATA":row},separators=(",",":"),sort_keys=True)
    except (ValueError,TypeError,RecursionError):
        return False
    digest=sha256(raw.encode()).hexdigest()
    with db:
        match=db.execute("SELECT * FROM matches WHERE guid=?",(guid,)).fetchone()
        if kind=="MATCH_STARTED":
            if not _is_duel(row) or not (selected_map:=_map(row.get("MAP"))) or not isinstance(row.get("PLAYERS"),list):
                return False
            # Retain non-human/unknown active entries as null: any such match fails official roster checking.
            roster=[_sid(p.get("STEAM_ID")) for p in row["PLAYERS"]
                    if isinstance(p,dict) and p.get("TEAM") not in SPECTATOR]
            if len(roster)>64:
                return False
            if not match:
                db.execute("INSERT INTO matches(guid,started,map,active_roster,fraglimit,timelimit) VALUES (?,?,?,?,?,?)",
                           (guid,now,selected_map,json.dumps(roster),_int(row.get("FRAG_LIMIT")),_int(row.get("TIME_LIMIT"))))
            elif not db.execute("SELECT 1 FROM events WHERE digest=?",(digest,)).fetchone():
                db.execute("UPDATE matches SET report_conflict=1 WHERE guid=?",(guid,))
        elif not match or not 0 <= now-match["started"] <= 21600:
            return False
        elif kind=="MATCH_REPORT":
            if not _is_duel(row) or _map(row.get("MAP"))!=match["map"] or row.get("ABORTED") not in (True,False,0,1):
                return False
            ended=int(bool(row["ABORTED"]) or row.get("RESTARTED",0) not in CLEAN)
            if match["end_at"] is None:
                db.execute("UPDATE matches SET end_at=?,aborted=? WHERE guid=?",(now,ended,guid))
            elif not db.execute("SELECT 1 FROM events WHERE digest=?",(digest,)).fetchone() and match["aborted"]!=ended:
                db.execute("UPDATE matches SET report_conflict=1 WHERE guid=?",(guid,))
        elif row.get("WARMUP") not in CLEAN or (match["end_at"] is not None and now-match["end_at"]>90):
            return False
        sql="INSERT OR IGNORE INTO events(guid,time,kind,digest,raw) VALUES (?,?,?,?,?)"
        return db.execute(sql,(guid,now,kind,digest,raw)).rowcount==1


def _derive(row):
    result={name:_int(row.get(field),-2147483648 if field=="SCORE" else 0) for field,name in FIELDS.items()}
    if result["frags"] is None or result["kills"] is None or result["deaths"] is None:
        return None
    result={k:v for k,v in result.items() if v is not None}
    weapons={}
    raw=row.get("WEAPONS")
    if isinstance(raw,dict):
        for name in sorted(WEAPON_NAMES & raw.keys()):
            weapon=raw[name]
            if not isinstance(weapon,dict):
                continue
            hits,shots,kills=(_int(weapon.get(f)) for f in ("H","S","K"))
            stats={k:v for k,v in (("hits",hits),("shots",shots),("kills",kills)) if v is not None}
            # Some splash/multipellet packet counters can produce H>S; don't synthesize a percentage.
            if shots and hits is not None and hits<=shots:
                stats["accuracy_pct"]=round(100*hits/shots,1)
            if stats:
                weapons[name.lower()]=stats
    if weapons:
        result["weapons"]=weapons
    return result


def confirmed_stats(path,state,group,expected_map,now=None):
    """Return public-safe stats aligned to the already-confirmed result order, or None."""
    result=state.get("results",{}).get(group,{})
    proof=result.get("proof","") if isinstance(result,dict) else ""
    if not path or not isinstance(proof,str) or not proof.startswith("stats:") or not (guid:=_guid(proof[6:].strip())):
        return None
    roster=state.get("groups",{}).get(group,[])
    order=result.get("order",[])
    players=state.get("players",{})
    scheduled=state.get("schedule",{}).get(group)
    if not expected_map or type(scheduled) is not int or len(roster)<2 or len(roster)>8 or sorted(roster)!=sorted(order):
        return None
    ids=[_sid(players.get(uid,{}).get("steam")) for uid in order]
    if None in ids or len(set(ids))!=len(ids):
        return None
    now=int(time.time()) if now is None else int(now)
    try:
        with closing(sqlite3.connect(Path(path).absolute().as_uri()+"?mode=ro",uri=True,timeout=.5)) as db:
            db.row_factory=sqlite3.Row
            match=db.execute("SELECT * FROM matches WHERE guid=?",(guid,)).fetchone()
            if not match or match["aborted"]!=0 or match["report_conflict"] or match["end_at"] is None:
                return None
            if not 4<=now-match["end_at"] or not scheduled-600<=match["started"]<=scheduled+1200:
                return None
            if match["map"]!=expected_map or match["fraglimit"]!=55 or match["timelimit"]!=15:
                return None
            start_roster=json.loads(match["active_roster"])
            if None in start_roster or sorted(start_roster)!=sorted(ids):
                return None
            rows={}
            for hit in db.execute("SELECT kind,raw FROM events WHERE guid=? AND kind IN ('PLAYER_STATS','PLAYER_DEATH')",(guid,)):
                row=json.loads(hit["raw"])["DATA"]
                if hit["kind"]=="PLAYER_DEATH":
                    for key in ("KILLER","VICTIM"):
                        p=row.get(key)
                        if isinstance(p,dict) and p.get("TEAM") in FREE and _sid(p.get("STEAM_ID")) not in ids:
                            return None
                    continue
                sid=_sid(row.get("STEAM_ID"))
                if row.get("WARMUP") not in CLEAN or row.get("ABORTED") not in CLEAN or row.get("QUIT") not in CLEAN:
                    continue
                if row.get("TEAM") in SPECTATOR or _int(row.get("PLAY_TIME"))==0:
                    continue
                if sid not in ids or not (derived:=_derive(row)):
                    return None
                if sid in rows and rows[sid]!=derived:
                    return None
                rows[sid]=derived
            if set(rows)!=set(ids):
                return None
            return [{"name":players[uid]["name"],**rows[sid]} for uid,sid in zip(order,ids)]
    except (sqlite3.Error,ValueError,KeyError,TypeError):
        # The official result feed must still refresh if the optional stats database is unavailable.
        return None


def authorized_socket(endpoint,password_file):
    import zmq
    if not re.fullmatch(r"tcp://(?:127\.0\.0\.1|\[::1\]):[1-9][0-9]{0,4}",endpoint):
        raise ValueError("ZMQ stats must use a loopback TCP endpoint")
    with os.fdopen(os.open(password_file,os.O_RDONLY|os.O_NOFOLLOW),"rb") as secret:
        if stat.S_IMODE(os.fstat(secret.fileno()).st_mode) & 0o077:
            raise ValueError("Stats password file must not be accessible by other users")
        password=secret.read(256).strip()
    if not 16<=len(password)<=128:
        raise ValueError("Stats password needs at least 16 bytes")
    ctx=zmq.Context.instance()
    sock=ctx.socket(zmq.SUB)
    sock.linger=0
    sock.rcvhwm=10000
    sock.maxmsgsize=MAX_PACKET
    sock.plain_username=b"stats"
    sock.plain_password=password
    sock.zap_domain=b"stats"
    sock.subscribe(b"")
    sock.connect(endpoint)
    return sock


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    serve=sub.add_parser("serve")
    serve.add_argument("--endpoint",default="tcp://127.0.0.1:28973")
    serve.add_argument("--password-file",required=True)
    sub.add_parser("counts")
    sub.add_parser("recent",help="Private organizer review: IDs, maps, times and packet counts only")
    args=p.parse_args()
    os.umask(0o077)
    with closing(private_connection(args.db)) as db:
        if args.command=="counts":
            count=db.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
            events=dict(db.execute("SELECT kind,COUNT(*) FROM events GROUP BY kind"))
            print(json.dumps({"matches":count,"events":events}))
            return
        if args.command=="recent":
            for row in db.execute("""
                SELECT m.guid,m.map,m.started,m.end_at,m.aborted,m.report_conflict,
                       (SELECT COUNT(*) FROM events e WHERE e.guid=m.guid AND e.kind='PLAYER_STATS') AS stats_packets
                FROM matches m ORDER BY m.started DESC LIMIT 25
            """):
                print(json.dumps(dict(row),separators=(",",":")))
            return
        sock=authorized_socket(args.endpoint,args.password_file)
        logging.info("Started loopback stats collector")
        with sock:
            while True:
                packet=sock.recv()
                ingest(db,packet)


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO,format="%(levelname)s %(message)s")
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
