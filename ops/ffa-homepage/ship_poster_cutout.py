"""Deploy the transparent ARENA1 poster and preserve its header strip."""
import hashlib,sys,os,tempfile,subprocess
from pathlib import Path
root=Path(sys.argv[1])
image=Path(sys.argv[2]).read_bytes()
dry="--check" in sys.argv[3:]
assert image[:4]==b"RIFF" and image[8:12]==b"WEBP"
home=root/"ffa-home.html"
js_name=b"main-ffa-quake-aceb207ef861.js"
a=b"arena1-no-allies-quake.webp"
b=b"arena1-no-allies-wall-cutout.webp"
src=root/"assets/ffa-home"/js_name.decode()
def one(data,old,new):
    assert data.count(old)==1,old
    return data.replace(old,new,1)
js=one(src.read_bytes(),a,b)
name=("main-ffa-quake-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
html=one(one(home.read_bytes(),a,b),js_name,name)
html=one(html,b"</head>","<style id=\"ffa-poster-wall\">\n.ffa-landing .ffa-hero .ffa-cover{background:transparent;overflow:visible}\n.ffa-landing .ffa-hero .ffa-cover::before{\n  content:\"\";grid-area:1/1/2/-1;display:block;align-self:stretch;position:static;inset:auto;\n  background:#161514;z-index:0;pointer-events:none\n}\n.ffa-landing .ffa-hero .ffa-cover-text,.ffa-landing .ffa-hero .ffa-game-badge{position:relative;z-index:1}\n</style>\n</head>".encode())
assert b"masthead-dark-v2.js" in html
assert b"championship-layout-v2.css" in html
def install(p,data):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(data);temp=Path(f.name)
    try:
        temp.chmod(0o644);os.replace(temp,p)
    finally:temp.unlink(missing_ok=True)
with tempfile.NamedTemporaryFile(suffix=".mjs") as f:
    f.write(js);f.flush()
    subprocess.run(["/opt/homebrew/bin/node","--check",f.name],check=True)
if not dry:
    install(root/"assets/ffa-editorial"/b.decode(),image)
    install(src.with_name(name.decode()),js)
    install(home,html)
print(name.decode(),hashlib.sha256(image).hexdigest())
