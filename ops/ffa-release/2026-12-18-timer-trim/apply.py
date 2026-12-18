"""Switch the homepage to the text numerals and editorial spacing."""
import argparse
import os
from pathlib import Path
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("public", type=Path)
parser.add_argument("--rollback", action="store_true")
args = parser.parse_args()
page = args.root / "ffa-home.html"
v1 = "assets/ffa-home/next-stage-v7.js"
v2 = "assets/ffa-home/next-stage-v8.js"
old, new = (v2, v1) if args.rollback else (v1, v2)

def write(path, data):
    if path.exists() and path.read_bytes() == data:
        return
    fd, temp = tempfile.mkstemp(prefix=".arena-match-type-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.chmod(temp, 0o644)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

before = page.read_text()
assert before.count(old) + before.count(new) == 1
write(args.root / new, (args.public / new).read_bytes())
write(page, before.replace(old, new).encode())

page=args.root/"tournaments/index.html"
old="assets/ffa-home/tournament-countdown-v1.js"
new="assets/ffa-home/tournament-countdown-v2.js"
if args.rollback: old,new=new,old
before=page.read_text()
assert before.count(old)+before.count(new)==1
write(args.root/new,(args.public/new).read_bytes())
write(page,before.replace(old,new).encode())
