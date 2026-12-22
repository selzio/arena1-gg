#!/usr/bin/env python3
"""Main ARENA1 FFA disk guard. Never delete demos; disable recording at <8 GiB."""
import argparse
import os
from pathlib import Path
import re
import shutil
import time
import uuid

HOME = Path("/srv/arenaql/pilot")
MARKER = ".demo-recording-paused"
MIN_FREE = 8 * 1024**3
EXPECTED = "arena1-ffa-production"
ENDPOINT = "tcp://127.0.0.1:28961"


def free_bytes(home):
    return shutil.disk_usage(home).free


def cvar(sock, name, zmq):
    sock.send_string(name)
    deadline = time.monotonic() + 3.0
    pattern = re.compile(r'"' + re.escape(name) + r'"\s+is:"([^"]*)"')
    while time.monotonic() < deadline:
        if sock.poll(max(1, int((deadline - time.monotonic()) * 1000)), zmq.POLLIN):
            for frame in sock.recv_multipart():
                match = pattern.search(frame.decode("utf-8", errors="replace"))
                if match:
                    return match.group(1).removesuffix("^7")
    raise RuntimeError("Local RCON cvar confirmation timed out: " + name)


def pause_recording(secret_path):
    import zmq
    password = secret_path.read_bytes().strip()
    if len(password) < 24:
        raise RuntimeError("RCON credential missing or invalid")
    context = zmq.Context()
    sock = context.socket(zmq.DEALER)
    try:
        sock.linger = 0
        sock.identity = ("arena1-demo-guard-" + uuid.uuid4().hex).encode("ascii")
        sock.plain_username = b"rcon"
        sock.plain_password = password
        sock.zap_domain = b"rcon"
        sock.connect(ENDPOINT)
        sock.send_string("register")
        if cvar(sock, "arena1_tournament_control", zmq) != EXPECTED:
            raise RuntimeError("Refusing to control a non-production ARENA1 server")
        if cvar(sock, "sv_demoRecord", zmq) != "0":
            sock.send_string("set sv_demoRecord 0")
            if cvar(sock, "sv_demoRecord", zmq) != "0":
                raise RuntimeError("The server did not confirm recording disabled")
            print("CRITICAL: recording disabled safely; existing demos retained.", flush=True)
    finally:
        sock.close()
        context.term()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="report disk status, make no changes")
    args = parser.parse_args()
    space = free_bytes(HOME)
    marker = HOME / MARKER
    if args.check_only:
        print(f"free_GiB={space / 1024**3:.2f} pause={marker.exists()} below_threshold={space < MIN_FREE}")
        return
    if space >= MIN_FREE and not marker.exists():
        return
    if not marker.exists():
        # O_EXCL avoids truncating a marker left by another concurrent check.
        try:
            fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w") as f:
                f.write(f"free_bytes={space}\nmanual_resume_required=true\n")
            print(f"CRITICAL: free space below 8 GiB ({space / 1024**3:.2f} GiB); persistent recording pause set.", flush=True)
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    pause_recording(credentials / "rcon.secret")


if __name__ == "__main__":
    main()
