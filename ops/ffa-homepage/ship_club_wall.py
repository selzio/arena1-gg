"""Ship the checked-in dark club masonry and shared stylesheet to public ARENA1 shells."""
import hashlib
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

root=Path(sys.argv[1])
viewer=Path(sys.argv[2])
backup=Path(sys.argv[3])
repo=Path(__file__).resolve().parents[2]
name="assets/arena1-unified/"
refs=b'/assets/arena1-unified/masthead-v5.css'
old=rb'/assets/arena1-unified/masthead-v4\.css(?=")'
paths=[
  root/"ffa-home.html", root/"index.html", root/"tournaments/index.html",
  root/"respawn-lab/index.html", root/"skill/respawn-lab/index.html",
  root/"skill/demos/index.html", root/"skill/trainer/index.html",
  viewer/"index.html",
]
planned=[]
for n,p in enumerate(paths):
    src=p.read_bytes()
    patched,k=re.subn(old,refs,src)
    assert k==1, f"Unexpected shared stylesheet reference: {p}"
    if p==root/"tournaments/index.html":
        assert patched==(repo/"ops/ffa-tournaments/index.html").read_bytes(), "Live tournaments diverges from GitHub source"
    planned.append((p,src,patched,n))

def put(p,data):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(data)
    try:
        os.chmod(tmp,0o644)
        os.replace(tmp,p)
    finally:
        tmp.unlink(missing_ok=True)

backup.mkdir(parents=True,exist_ok=False)
for p,src,_,i in planned:
    (backup/f"{i}.html").write_bytes(src)
(backup/"paths.txt").write_text("\n".join(str(x[0]) for x in planned)+"\n")
wall=(repo/("public/"+name+"arena1-club-wall-v1.webp")).read_bytes()
assert hashlib.sha1(f"blob {len(wall)}\0".encode()+wall).hexdigest()=="3b2f3090cfd76936e025d6820e2605fd4c7e9149"
for file in ("arena1-club-wall-v1.webp","masthead-v5.css"):
    put(root/(name+file),(repo/("public/"+name+file)).read_bytes())
for p,_,patched,_ in planned:
    put(p,patched)
print("Updated", len(planned), "entrypoints; rollback in", backup)
