"""Install the GitHub-reviewed shared ARENA1 masthead on existing public shells."""
import os,sys,tempfile
from pathlib import Path
root,viewer,asset=map(Path,sys.argv[1:4])
paths=[root/"ffa-home.html",root/"index.html",root/"tournaments/index.html",root/"respawn-lab/index.html",root/"skill/respawn-lab/index.html",root/"skill/demos/index.html",root/"skill/trainer/index.html",viewer/"index.html"]
a,b=b"masthead-v5.css",b"masthead-v6.css"
plans=[]
for p in paths:
    src=p.read_bytes()
    assert src.count(a)==1 and b"masthead-dark-v2.js" in src,(p,src.count(a))
    plans.append((p,src,src.replace(a,b,1)))
css=asset.read_bytes()
assert b"arena1-club-wall-v1.webp" in css and b"rgba(27,23,20,.80)" in css
def put(p,data):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(data);tmp=Path(f.name)
    try:
        tmp.chmod(0o644);os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
backup=Path(tempfile.mkdtemp(prefix="arena1-warm-menu-rollback-",dir="/tmp"))
(backup/"paths.txt").write_text("\n".join(str(p) for p,_,_ in plans)+"\n")
for n,(_,src,_) in enumerate(plans):(backup/f"{n}.html").write_bytes(src)
put(root/"assets/arena1-unified"/b.decode(),css)
for p,_,dst in plans:put(p,dst)
print("Updated",len(plans),"page shells")
