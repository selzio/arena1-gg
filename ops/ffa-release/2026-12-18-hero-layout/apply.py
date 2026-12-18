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


asset="assets/ffa-editorial/hero-layout-v1.css"
link=f'<link rel="stylesheet" href="/{asset}">'
anchor='<link rel="stylesheet" href="/assets/arena1-unified/arena-type-v1.css">'
before=page.read_text()
assert before.count(anchor)==1 and before.count(link)<=1
if args.rollback:
    after=before.replace(link+"\n","")
else:
    write(args.root/asset,(args.public/asset).read_bytes())
    after=before if link in before else before.replace(anchor,anchor+"\n"+link)
write(page,after.encode())
