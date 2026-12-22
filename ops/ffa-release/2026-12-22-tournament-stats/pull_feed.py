"""Atomic Mac feed pull using a VPS forced-command, read-only SSH key."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

MAX=4*1024*1024
PRIVATE={"steam","steamid","steam_id","discord_id","discord_user_id","password","token","secret",
         "rcon","rcon_password","checkin_password","proof","match_guid","server_password"}

def _keys(value):
    if isinstance(value,dict):
        for key,v in value.items():
            yield key.casefold()
            yield from _keys(v)
    elif isinstance(value,list):
        for v in value:
            yield from _keys(v)

def validate(raw,now):
    if not 0<len(raw)<=MAX:
        raise ValueError("invalid feed size")
    data=json.loads(raw)
    if not isinstance(data,dict) or set(data)!={"updated_at","events"}:
        raise ValueError("invalid feed envelope")
    stamp=data["updated_at"]
    if type(stamp) is not int or not now-90 <= stamp <= now+30:
        raise ValueError("feed is stale or has a future timestamp")
    if not isinstance(data["events"],list) or len(data["events"])>1000:
        raise ValueError("invalid event list")
    for event in data["events"]:
        if (not isinstance(event,dict) or not isinstance(event.get("id"),str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",event["id"])
            or not isinstance(event.get("title"),str) or not isinstance(event.get("phase"),str)):
            raise ValueError("invalid public event")
    if PRIVATE.intersection(_keys(data)):
        raise ValueError("unexpected private fields in feed")
    return stamp

def update(raw,target,now):
    stamp=validate(raw,now)
    if not target.parent.is_dir() or target.is_symlink():
        raise ValueError("invalid local feed path")
    if target.is_file():
        try:
            current=json.loads(target.read_bytes()).get("updated_at")
        except (ValueError,AttributeError):
            current=None
        if type(current) is int and current>=stamp:
            return False
    fd,tmp=tempfile.mkstemp(prefix=".arena1-feed-relay-",dir=target.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp,0o644)
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host",required=True)
    p.add_argument("--key",required=True,type=Path)
    p.add_argument("--target",required=True,type=Path)
    a=p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",a.host):
        p.error("invalid relay hostname")
    cmd=["/usr/bin/ssh","-T","-o","IdentitiesOnly=yes","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
         "-o","UpdateHostKeys=no","-o","ConnectTimeout=5","-i",str(a.key),"--","arena1feed@"+a.host]
    try:
        raw=subprocess.run(cmd,check=True,capture_output=True,timeout=12).stdout
        updated=update(raw,a.target,time.time())
    except (OSError,ValueError,RecursionError,subprocess.SubprocessError) as e:
        raise SystemExit("ARENA1 feed pull did not replace target: "+type(e).__name__)
    print("ARENA1 public feed updated" if updated else "ARENA1 feed not newer; kept existing file")

if __name__=="__main__":
    main()
