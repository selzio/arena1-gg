#!/usr/bin/env python3
"""Check the live Quake server over UDP; does not join a real match."""
import argparse
import socket

p = argparse.ArgumentParser()
p.add_argument("--host", default="127.0.0.1")
p.add_argument("--port", default=27961, type=int)
p.add_argument("--map", default="almostlost")
args = p.parse_args()
prefix = b'\xff' * 4
challenge = "arena1-smoke"
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.settimeout(4)
    s.connect((args.host, args.port))
    s.send(prefix + f"getstatus {challenge}\n".encode("ascii"))
    reply = s.recv(16384)
    assert reply.startswith(prefix + b"statusResponse\n"), repr(reply[:120])
    raw = reply.split(b"\n", 2)[1].decode("latin-1")
    fields = raw.lstrip("\\").split("\\")
    out = dict(zip(fields[::2], fields[1::2]))
    assert out.get("challenge") == challenge, out
    assert out.get("mapname") == args.map, out
    assert out.get("g_gametype") == "0", out
    print({k: out.get(k) for k in ("sv_hostname", "mapname", "g_gametype", "sv_maxclients")})
    s.send(prefix + b"getchallenge\n")
    reply = s.recv(4096)
    assert reply.startswith(prefix + b"challengeResponse"), repr(reply[:120])
    print("Connection challenge OK")
