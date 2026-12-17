"""Ship the shared dark-only menu to ARENA1's existing public shells."""
import os,re,sys,tempfile,subprocess
from pathlib import Path
root,viewer,asset,bak=map(Path,sys.argv[1:5])
dry="--check" in sys.argv[5:]
paths=[root/"ffa-home.html",root/"index.html",root/"tournaments/index.html",root/"respawn-lab/index.html",root/"skill/respawn-lab/index.html",root/"skill/demos/index.html",root/"skill/trainer/index.html",viewer/"index.html"]
plans=[]
for p in paths:
    old=p.read_bytes()
    new,k=re.subn(rb'/assets/arena1-unified/masthead-v1\.js(?:\?rev=[a-f0-9]+)?(?=")',b'/assets/arena1-unified/masthead-dark-v2.js',old)
    assert k==1,(str(p),k)
    # Set the initial theme before shared styles paint; leave embedded apps intact.
    new,k=re.subn(rb'(<html\b[^>]*?)\sdata-theme="[^"]*"',rb'\1 data-theme="dark"',new,count=1,flags=re.I)
    if not k: new,k=re.subn(rb'<html\b',b'<html data-theme="dark"',new,count=1,flags=re.I)
    assert k==1
    plans.append((p,old,new))
subprocess.run(["/opt/homebrew/bin/node","--check",str(asset)],check=True)
js=asset.read_bytes()
assert b"keepDark" in js and b"themeButton" not in js
def put(p,data):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(data);tmp=Path(f.name)
    try:
        tmp.chmod(0o644);os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
if not dry:
    bak.mkdir()
    for i,(p,old,new) in enumerate(plans):(bak/f"{i}.html").write_bytes(old)
    (bak/"paths.txt").write_text("\n".join(str(p) for p,_,_ in plans)+"\n")
    put(root/"assets/arena1-unified/masthead-dark-v2.js",js)
    for p,_,new in plans:put(p,new)
print("Checked",len(plans),"ARENA1 shells")
