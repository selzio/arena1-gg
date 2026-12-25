"""ARENA1 FFA control daemon. Unix socket on VPS, stock Quake Live loopback ZMQ only."""
import argparse
import asyncio
import fcntl
import json
import logging
import os
import re
import secrets
import socket
import sqlite3
import stat
import struct
import tempfile
import time
from contextlib import closing
from pathlib import Path

from game_control import GameControlError, GUID, MAPS, MAX_FRAME, STEAM, active_binding

LOG = logging.getLogger("arena1.control")
FACTORY = "arena1ffa"
READY_HOLD = "2"
READY_ALL = "1.0"
BINDING_KEYS = ("channel", "message", "match", "map", "steam", "spectators")
SAFE_CVARS = {
    "arena1_tournament_control", "zmq_rcon_ip", "zmq_stats_ip", "g_gametype",
    "g_gameState", "g_doWarmup", "sv_warmupReadyPercentage", "g_allowVote",
    "g_password", "sv_maxClients", "g_maxGameClients", "fraglimit", "timelimit", "bot_minplayers",
}


def check(condition, error="server-unverified"):
    if not condition:
        raise GameControlError(error)


def read_secret(path):
    st = path.stat()
    if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077:
        raise ValueError("Unsafe RCON or stats credential permissions")
    value = path.read_bytes().strip()
    if not re.fullmatch(rb"[A-Za-z0-9_-]{24,99}", value):
        raise ValueError("Invalid RCON or stats credential file")
    return value


def atomic_write(path, content):
    fd, name = tempfile.mkstemp(prefix=path.name + "-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        Path(name).unlink(missing_ok=True)


def launch_db(db, profiles, channel, match, op):
    def connect(path):
        return sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=2)
    with closing(connect(db)) as conn:
        row = conn.execute("SELECT data FROM tournament WHERE id=1").fetchone()
    check(bool(row), "bad-request")
    state = json.loads(row[0])
    expected = active_binding(state, channel, match, op=op)
    if observers := state.get("observers", {}).get(match):
        with closing(connect(profiles)) as conn:
            slots = ",".join("?" for _ in observers)
            expected["spectators"] = sorted({sid for (sid,) in conn.execute(
                f"SELECT steam_id FROM player_profiles WHERE discord_id IN ({slots})", observers)
                if isinstance(sid,str) and STEAM.fullmatch(sid) and sid not in expected["steam"]})
    return expected, state["schedule"][match]


def parse_status(lines):
    map_rows = [re.fullmatch(r"map:\s*([a-z0-9_]+)", line) for line in lines]
    maps = [m[1] for m in map_rows if m]
    check(len(maps) == 1 and any(re.fullmatch(r"num\s+score\s+ping\s+name\s+.*\bsteamid", line) for line in lines))
    clients = []
    for line in lines:
        if re.match(r"^\s*\d+\s", line):
            tail = line.split()[-1]
            clients.append(tail if STEAM.fullmatch(tail) else "unknown")
    return maps[0], clients


class QuakeRcon:
    def __init__(self, context, zmq, port, secret, password_cfg, marker):
        self.context, self.zmq, self.port, self.secret = context, zmq, port, secret
        self.password_cfg, self.marker = password_cfg, marker
        self.identity_bytes = b"arena1-control"
        self.dealer = None

    def open_dealer(self):
        dealer=self.context.socket(self.zmq.DEALER)
        dealer.linger=0
        dealer.identity=self.identity_bytes
        dealer.plain_username=b"rcon"
        dealer.plain_password=self.secret
        dealer.zap_domain=b"rcon"
        dealer.connect(f"tcp://127.0.0.1:{self.port}")
        return dealer

    async def command(self, cmd):
        if self.dealer is None:
            self.dealer=self.open_dealer()
            await self.dealer.send_string("register")
            await asyncio.sleep(0.1)
        dealer=self.dealer
        unique = "arena1ack" + secrets.token_hex(8)
        await dealer.send_string(cmd)
        await dealer.send_string("echo " + unique)
        stop = time.monotonic() + 1.7
        lines = []
        while time.monotonic() < stop and len(lines) < 512:
            left = max(1, int((stop-time.monotonic())*1000))
            if not await dealer.poll(left):
                break
            for msg in await dealer.recv_multipart():
                row = msg.decode("utf-8","replace").strip()
                if row.removesuffix("^7").strip() == unique:
                    return lines
                if not row.startswith("zmq RCON command"):
                    lines.extend(row.splitlines())
        dealer.close()
        self.dealer=None
        raise GameControlError("server-unverified")

    async def cvar(self, name):
        check(name in SAFE_CVARS)
        expr = re.compile(rf'^"{re.escape(name)}" is:"([^"]*)"', re.IGNORECASE)
        matches = [expr.match(row) for row in await self.command(name)]
        values = [m[1].removesuffix("^7") for m in matches if m]
        check(len(values) == 1)
        return values[0]

    async def identity(self):
        check(await self.cvar("arena1_tournament_control") == self.marker)
        check(await self.cvar("zmq_rcon_ip") == "127.0.0.1")
        check(await self.cvar("zmq_stats_ip") == "127.0.0.1")
        for key, expected in {
            "g_gametype":"0", "g_doWarmup":"1", "sv_maxClients":"16",
            "g_maxGameClients":"8", "fraglimit":"55", "timelimit":"15", "bot_minplayers":"0",
        }.items():
            check(await self.cvar(key) == expected)

    async def assert_empty(self):
        check(await self.cvar("g_gameState")=="PRE_GAME", "busy")
        _, clients = parse_status(await self.command("status"))
        check(not clients, "busy")

    async def set_password(self, password):
        # Avoid putting the chosen join password into RCON command/echo text.
        atomic_write(self.password_cfg, f'set g_password "{password}"\n')
        try:
            await self.command("exec arena1-private-password.cfg")
            check(secrets.compare_digest(await self.cvar("g_password"), password))
        finally:
            self.password_cfg.unlink(missing_ok=True)

    async def prepare(self, map_name, password):
        check(map_name in MAPS.values())
        await self.identity()
        await self.assert_empty()
        await self.set_password(password)
        await self.command("set g_allowVote 0")
        await self.command(f"map {map_name} {FACTORY}")
        await self.command(f"set sv_warmupReadyPercentage {READY_HOLD}")
        await self.command("map_restart 0")
        await self.identity()
        check(await self.cvar("g_allowVote")=="0")
        check(float(await self.cvar("sv_warmupReadyPercentage"))==float(READY_HOLD))
        actual, _ = parse_status(await self.command("status"))
        check(actual==map_name)
        check(secrets.compare_digest(await self.cvar("g_password"),password))

    async def arm(self, binding):
        await self.identity()
        check(await self.cvar("g_gameState")=="PRE_GAME","not-ready")
        check(await self.cvar("g_allowVote")=="0")
        check(float(await self.cvar("sv_warmupReadyPercentage"))==float(READY_HOLD))
        actual, clients = parse_status(await self.command("status"))
        correct, permitted = set(binding["steam"]), set(binding["spectators"])
        check(actual==binding["map"] and len(clients)==len(set(clients))
              and correct <= set(clients) <= correct | permitted, "not-ready")
        await self.command(f"set sv_warmupReadyPercentage {READY_ALL}")
        await self.command("map_restart 0")
        check(float(await self.cvar("sv_warmupReadyPercentage"))==float(READY_ALL))

    async def close(self):
        await self.identity()
        check(await self.cvar("g_gameState") in ("PRE_GAME", "POST_GAME"),"busy")
        await self.set_password(secrets.token_urlsafe(24))

    async def finish(self, binding):
        """Dedicated tournament server only, after a verified MATCH_REPORT."""
        await self.identity()
        check(await self.cvar("g_gameState") in ("PRE_GAME", "POST_GAME"), "busy")
        await self.set_password(secrets.token_urlsafe(24))
        allowed=set(binding["steam"]) | set(binding["spectators"])
        # Recheck the slot on every iteration, never kick an unknown player.
        for _ in range(16):
            lines=await self.command("status")
            actual, clients=parse_status(lines)
            check(set(clients)<=allowed,"review")
            if not clients:
                break
            rows=[line.split() for line in lines if re.match(r"^\s*\d+\s",line)]
            check(rows and rows[0][-1] in allowed and rows[0][0].isdigit(),"review")
            await self.command("clientkick " + str(int(rows[0][0])))
            await asyncio.sleep(0.2)
        else:
            check(False,"busy")
        await self.command("map_restart 0")
        await self.assert_empty()



def report_profile(data, map_name):
    return (data.get("MAP")==map_name and data.get("FACTORY")==FACTORY
            and data.get("GAME_TYPE") in ("FFA","FREE_FOR_ALL")
            and data.get("FRAG_LIMIT")==55 and data.get("TIME_LIMIT")==15)


class MatchLease:
    def __init__(self, path, ql, resolve):
        self.path, self.ql, self.resolve = path, ql, resolve
        self.saved = json.loads(path.read_text()) if path.exists() else {}
        # A restarted subscriber may have missed STARTED/REPORT in transit.
        if self.saved.get("phase") in ("preparing","warming","arming","armed","running"):
            self.update(phase="review")
        self.lock = asyncio.Lock()
        self.stats_alive = False

    def update(self, **values):
        self.saved.update(values)
        atomic_write(self.path,json.dumps(self.saved,separators=(",",":"))+"\n")

    def same(self, binding):
        return all(binding[k] == self.saved.get("binding",{}).get(k) for k in BINDING_KEYS)

    async def request(self, req):
        async with self.lock:
            verified, start = self.resolve(req)
            check(req == verified,"bad-request")
            op = req["op"]
            fields = {k:verified[k] for k in BINDING_KEYS}
            response = {k:req[k] for k in ("v","channel","message","match","map")}
            response["ok"] = True
            phase = self.saved.get("phase")
            if op == "prepare":
                check(phase in (None,"locked"),"busy")
                check(self.stats_alive)
                # Do not overwrite the old lease if the wrong engine or nonempty
                # server was selected: prove the target before touching its state.
                await self.ql.identity()
                await self.ql.assert_empty()
                self.saved = {}
                self.update(binding=fields,phase="preparing")
                password=secrets.token_urlsafe(24)
                try:
                    await self.ql.prepare(req["map"],password)
                except Exception:
                    self.update(phase="review")
                    raise
                self.update(phase="warming")
                response["password"]=password
            else:
                check(self.same(fields),"not-bound")
                if op == "arm":
                    check(phase=="warming" and time.time()>=start and self.stats_alive,"not-ready")
                    self.update(phase="arming")
                    try:
                        await self.ql.arm(req)
                    except GameControlError as e:
                        self.update(phase="warming" if e.code=="not-ready" else "review")
                        raise
                    except Exception:
                        self.update(phase="review")
                        raise
                    self.update(phase="armed")
                elif op == "access":
                    check(phase in ("warming","armed","running") and self.stats_alive,"not-ready")
                    await self.ql.identity()
                    response["password"]=await self.ql.cvar("g_password")
                elif op == "finish":
                    check(phase in ("finished","locked") and bool(self.saved.get("rows")),"no-result")
                    if phase != "locked":
                        await self.ql.finish(req)
                        self.update(phase="locked")
                elif op == "result":
                    check(phase in ("finished","locked"),"no-result")
                    rows, guid = self.saved.get("rows"),self.saved.get("guid")
                    check(isinstance(rows,list) and len(rows)==len(req["steam"]) and isinstance(guid,str),"review")
                    response.update(rows=rows,guid=guid,phase="finished")
                elif op == "close":
                    check(phase not in ("preparing","arming","running"),"busy")
                    if phase != "locked":
                        await self.ql.close()
                        self.update(phase="locked")
                elif op != "status":
                    raise GameControlError("bad-request")
            response.setdefault("phase",self.saved["phase"])
            return response

    async def observe(self, data):
        async with self.lock:
            phase=self.saved.get("phase")
            if phase not in ("warming","armed","running") or not isinstance(data,dict):
                return
            p=data.get("DATA")
            if not isinstance(p,dict):
                return
            kind=data.get("TYPE")
            expected=self.saved["binding"]
            guid=p.get("MATCH_GUID")
            if kind == "MATCH_STARTED":
                ids=p.get("PLAYERS")
                valid=(phase=="armed" and isinstance(guid,str) and GUID.fullmatch(guid)
                       and report_profile(p,expected["map"]) and isinstance(ids,list)
                       and len(ids)==len(expected["steam"]) and all(isinstance(row,dict) for row in ids)
                       and sorted(str(row.get("STEAM_ID","")) for row in ids)==sorted(expected["steam"]))
                self.update(phase="running",guid=guid,scores={}) if valid else self.update(phase="review")
            elif phase == "running" and guid == self.saved.get("guid"):
                if kind == "PLAYER_STATS" and p.get("WARMUP") is False:
                    sid=str(p.get("STEAM_ID","")); rank=p.get("RANK")
                    if rank == -1 and sid in expected["spectators"] and not p.get("QUIT"):
                        return
                    if (sid not in expected["steam"] or p.get("QUIT") or p.get("ABORTED")
                            or type(rank) is not int or not 1<=rank<=len(expected["steam"])
                            or type(p.get("SCORE")) is not int or p.get("TIED_RANK")):
                        self.update(phase="review")
                        return
                    scores=dict(self.saved["scores"]); previous=scores.get(sid)
                    entry=(rank,p["SCORE"])
                    if previous is not None and tuple(previous)!=entry:
                        self.update(phase="review")
                        return
                    scores[sid]=entry
                    self.update(scores=scores)
                elif kind=="MATCH_REPORT":
                    scores=self.saved["scores"]
                    complete=(report_profile(p,expected["map"]) and p.get("ABORTED") is False
                              and p.get("RESTARTED")==0
                              and re.search(r"frag.?limit|time.?limit",str(p.get("EXIT_MSG","")),re.I)
                              and set(scores)==set(expected["steam"])
                              and sorted(row[0] for row in scores.values())==list(range(1,len(scores)+1))
                              and len({row[1] for row in scores.values()})==len(scores))
                    ranked=sorted(scores.items(),key=lambda item:item[1][0])
                    if complete and all(ranked[j][1][1]>ranked[j+1][1][1] for j in range(len(ranked)-1)):
                        self.update(phase="finished",rows=[dict(steam=sid,score=s[1]) for sid,s in ranked])
                    else:
                        self.update(phase="review")


async def stats_reader(context, zmq, port, secret, matches):
    subscriber=context.socket(zmq.SUB)
    subscriber.linger=0
    subscriber.plain_username=b"stats"
    subscriber.plain_password=secret
    subscriber.zap_domain=b"stats"
    subscriber.setsockopt(zmq.SUBSCRIBE,b"")
    subscriber.setsockopt(zmq.MAXMSGSIZE,2_000_000)
    monitor=subscriber.get_monitor_socket(events=zmq.EVENT_HANDSHAKE_SUCCEEDED|zmq.EVENT_DISCONNECTED)
    from zmq.utils.monitor import recv_monitor_message
    subscriber.connect(f"tcp://127.0.0.1:{port}")
    poller=zmq.asyncio.Poller()
    poller.register(subscriber,zmq.POLLIN)
    poller.register(monitor,zmq.POLLIN)
    try:
        while True:
            events=dict(await poller.poll())
            if monitor in events:
                event=await recv_monitor_message(monitor)
                matches.stats_alive=event["event"]==zmq.EVENT_HANDSHAKE_SUCCEEDED
                if matches.stats_alive:
                    LOG.info("Dedicated statistics stream authenticated")
                if not matches.stats_alive:
                    async with matches.lock:
                        if matches.saved.get("phase") in ("armed","running"):
                            matches.update(phase="review")
            if subscriber in events and matches.stats_alive:
                try:
                    await matches.observe(await subscriber.recv_json())
                except (UnicodeError,ValueError):
                    LOG.warning("Ignoring malformed private game event")
            elif subscriber in events:
                await subscriber.recv()
    finally:
        matches.stats_alive=False
        monitor.close();subscriber.close()


async def run(opts):
    import zmq
    import zmq.asyncio
    os.umask(0o077)
    socket_path=opts.socket.resolve()
    directory=socket_path.parent
    st=directory.stat()
    if not stat.S_ISDIR(st.st_mode) or st.st_mode & 0o022 or st.st_uid!=os.geteuid():
        raise ValueError("Unix socket directory must be owned by the control user and not writable by others")
    st=opts.lease.parent.stat()
    if st.st_mode & 0o077 or st.st_uid!=os.geteuid():
        raise ValueError("Private lease directory must have mode 0700")
    if opts.rcon_port==opts.stats_port or not all(1024<=p<=65535 for p in (opts.rcon_port,opts.stats_port)):
        raise ValueError("Invalid dedicated loopback TCP ports")
    lock=(directory/"control.lock").open("w")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if socket_path.exists() or socket_path.is_symlink():
        if not stat.S_ISSOCK(socket_path.lstat().st_mode):
            raise ValueError("Existing control path is not a socket")
        socket_path.unlink()
    context=zmq.asyncio.Context()
    ql=QuakeRcon(context,zmq,opts.rcon_port,read_secret(opts.rcon_secret),
                 opts.quake_base/"arena1-private-password.cfg",opts.marker)
    if opts.verify_startup:
        await ql.identity()
        LOG.info("Dedicated Quake identity and profile verified")
    def resolve(req):
        check(isinstance(req,dict) and req.get("v")==1 and req.get("channel")==opts.channel
              and isinstance(req.get("match"),str) and isinstance(req.get("op"),str),"bad-request")
        return launch_db(opts.db,opts.profiles,opts.channel,req["match"],req["op"])
    matches=MatchLease(opts.lease,ql,resolve)

    async def handle(reader,writer):
        try:
            conn=writer.get_extra_info("socket")
            _, uid, _ = struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            check(uid==opts.bot_uid,"bad-request")
            line=await asyncio.wait_for(reader.readline(),2)
            response=await matches.request(json.loads(line))
        except GameControlError as e:
            response=dict(ok=False,error=e.code)
        except Exception as e:
            LOG.warning("Game control request failed: %s",type(e).__name__)
            response=dict(ok=False,error="server-unverified")
        try:
            writer.write(json.dumps(response,separators=(",",":")).encode()+b"\n")
            await writer.drain()
        except OSError:
            pass
        finally:
            writer.close()

    server=await asyncio.start_unix_server(handle,path=socket_path,limit=MAX_FRAME)
    os.chmod(socket_path,0o660 if opts.bot_uid != os.geteuid() else 0o600)
    stream=asyncio.create_task(stats_reader(context,zmq,opts.stats_port,read_secret(opts.stats_secret),matches))
    try:
        async with server:
            await asyncio.gather(server.serve_forever(),stream)
    finally:
        stream.cancel()
        context.destroy(linger=0)
        socket_path.unlink(missing_ok=True)
        lock.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-startup",action="store_true")
    for key in ("socket","lease","db","profiles","quake-base","rcon-secret","stats-secret"):
        parser.add_argument("--"+key,type=Path,required=True)
    for key in ("channel","bot-uid","rcon-port","stats-port"):
        parser.add_argument("--"+key,type=int,required=True)
    parser.add_argument("--marker",required=True)
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(parser.parse_args()))


if __name__=="__main__":
    main()
