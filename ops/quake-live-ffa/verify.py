#!/usr/bin/env python3
"""Use the game's Steam A2S_INFO query to check the local server."""
import argparse
import socket

p = argparse.ArgumentParser()
p.add_argument("--host", default="127.0.0.1")
p.add_argument("--port", default=27961, type=int)
p.add_argument("--map", default="almostlost")
args = p.parse_args()
prefix = b'\xff' * 4
query = prefix + b'TSource Engine Query\x00'
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.settimeout(4)
    s.connect((args.host, args.port))
    s.send(query)
    reply = s.recv(16384)
    if reply.startswith(prefix + b'A'):
        assert len(reply) == 9, repr(reply)
        s.send(query + reply[5:9])
        reply = s.recv(16384)
assert reply.startswith(prefix + b'I'), repr(reply[:120])
fields = reply[6:].split(b'\x00', 4)
assert len(fields) == 5, repr(reply[:120])
name, mapname, folder, game = [item.decode("utf-8", "replace") for item in fields[:4]]
assert mapname.lower() == args.map.lower(), (name, mapname, game)
assert game == "Free For All", (name, mapname, game)
print(f"{name} | map={mapname} | game={game} | {args.host}:{args.port}/udp")
