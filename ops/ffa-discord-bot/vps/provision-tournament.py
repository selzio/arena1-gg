"""Create only the isolated tournament profile and local bridge config, never print secrets."""
import os
import pwd
import grp
import secrets
import shutil
from pathlib import Path
import sys

def main():
    if os.geteuid()!=0 or len(sys.argv)!=2 or not sys.argv[1].isdigit():
        raise SystemExit("Run as root with official Discord channel ID")
    channel=sys.argv[1]
    here=Path(__file__).resolve().parent
    server=Path("/srv/arenaql/tournament")
    base=server/"baseq3"
    private=Path("/etc/arena1/tournament-private")
    if server.exists() or private.exists():
        raise SystemExit("Tournament profile already exists; inspect it instead of overwriting")
    uid=pwd.getpwnam("arenaql").pw_uid
    gid=grp.getgrnam("arenaql").gr_gid
    for directory in (server,base,base/"scripts",server/"demos"):
        directory.mkdir(mode=0o750)
        os.chown(directory,uid,gid)
    private.mkdir(mode=0o700)
    keys={x:secrets.token_urlsafe(24) for x in ("rcon","stats","join")}
    for key in ("rcon","stats"):
        file=private/(key+".secret")
        file.write_text(keys[key]+"\n")
        file.chmod(0o600)
    cfg=(here/"tournament-profile/server.cfg.template").read_text()
    for key,value in keys.items():
        cfg=cfg.replace("@"+key.upper()+"_PASSWORD@",value)
    target=base/"server.cfg"
    target.write_text(cfg)
    os.chown(target,uid,gid);target.chmod(0o600)
    for name in ("arena1-mappool.txt","arena1-workshop.txt","scripts/arena1-tournament.factories"):
        target=base/name
        shutil.copyfile(here/"tournament-profile"/name,target)
        os.chown(target,uid,gid);target.chmod(0o640)
    # Quake versions that use the ZMQ password file get a private copy;
    # the explicit separate RCON and stats settings remain authoritative.
    file=base/"zmqpass.txt";file.write_text(keys["rcon"]+"\n")
    os.chown(file,uid,gid);file.chmod(0o600)
    config=Path("/etc/arena1/tournament-bridge.env")
    config.write_text(f"STAGE_DB=/var/lib/arena1bot/db/stage-{channel}.sqlite3\nPROFILES_DB=/var/lib/arena1bot/db/profiles.sqlite3\nTOURNAMENT_CHANNEL={channel}\nBOT_UID={pwd.getpwnam('arena1bot').pw_uid}\n")
    config.chmod(0o600)
    print("Dedicated tournament profile provisioned; no existing game services changed.")
if __name__=="__main__":
    main()
