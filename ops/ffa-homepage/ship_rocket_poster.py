"""Replace the homepage poster asset with the approved Rocket Launcher revision."""
import hashlib,os,sys,tempfile,re,subprocess
from pathlib import Path
root,src=map(Path,sys.argv[1:3])
image=src.read_bytes()
assert hashlib.sha1(f"blob {len(image)}\0".encode()+image).hexdigest()=="5a4a976b5ce4b866b4b431c5caa183960ec0f11a"
html=root/"ffa-home.html"
old=html.read_bytes()
source=b"main-ffa-a1hero-7487799a54cd.js"
assert old.count(source)==1 and b"masthead-v5.css" in old and b"ffa-club-hero" in old
assert old.count(b"/assets/ffa-editorial/arena1-no-allies.webp")==1
base=root/"assets/ffa-home"/source.decode()
js=base.read_bytes()
old_art=b"/assets/ffa-editorial/arena1-no-allies.webp"
new_art=b"/assets/ffa-editorial/arena1-no-allies-rocket.webp"
assert js.count(old_art)==1
js=js.replace(old_art,new_art,1)
ver=("main-ffa-rocket-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
def install(path,data,check=False):
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".js" if check else "",delete=False) as handle:
        handle.write(data); temp=Path(handle.name)
    try:
        if check:subprocess.run(["/opt/homebrew/bin/node","--check",str(temp)],check=True)
        temp.chmod(0o644);os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)
install(root/"assets/ffa-editorial/arena1-no-allies-rocket.webp",image)
install(base.with_name(ver.decode()),js,True)
install(html,old.replace(old_art,new_art,1).replace(source,ver,1))
print(ver.decode())
