"""Use a shared two-family stylesheet in each public ARENA1 shell."""
import argparse
from pathlib import Path
import os
import re
import tempfile

P=argparse.ArgumentParser()
P.add_argument("root",type=Path)
P.add_argument("viewer",type=Path)
P.add_argument("public",type=Path)
P.add_argument("--rollback",action="store_true")
a=P.parse_args()
asset="assets/arena1-unified/arena-type-v1.css"
link=f'<link rel="stylesheet" href="/{asset}">'
shells=[a.root/n for n in ("ffa-home.html","tournaments/index.html","index.html","skill/demos/index.html","skill/respawn-lab/index.html","respawn-lab/index.html","skill/trainer/index.html")]+[a.viewer]
anchor=re.compile(r'<link rel="stylesheet" href="/assets/arena1-unified/arena-(?:site-light-v5|tool-flat-v1)\.css">')
writes={}
for path in shells:
    before=path.read_text()
    assert len(anchor.findall(before))==1 and before.count(link)<=1,path
    if a.rollback:
        after=before.replace(link+"\n","")
    elif link in before:
        after=before
    else:
        after=anchor.sub(lambda m:m.group()+ "\n"+link+"\n",before,count=1)
    if after!=before:
        writes[path]=after.encode()
if not a.rollback:
    writes={a.root/asset:(a.public/asset).read_bytes(),**writes}
for path,data in writes.items():
    if path.exists() and path.read_bytes()==data: continue
    fd,tmp=tempfile.mkstemp(prefix=".arena-type-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream: stream.write(data)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
print(f"Checked {len(shells)} shells.")
