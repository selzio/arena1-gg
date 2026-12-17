"""Install the approved club flyer as a cover; preserve all current shared styles."""
import hashlib,os,re,subprocess,sys,tempfile
from pathlib import Path
root,source,webp=map(Path,sys.argv[1:4])
blob=webp.read_bytes()
assert hashlib.sha1(f"blob {len(blob)}\0".encode()+blob).hexdigest()=="fd4de88c7af30b6042fd6b951f2438af1c480446"
entry=root/"ffa-home.html"
html=entry.read_bytes()
assert b"masthead-v4.css" in html and b"championship-blocks-v1.css" in html and b"next-stage-v4.js" in html and b"ffa-stage-editorial-layout" in html
prev=b"main-ffa-numbers-09b50a7592c1.js"
assert html.count(prev)==1 and b"ffa-club-hero" not in html
js=(root/"assets/ffa-home"/prev.decode()).read_bytes()
needle=b'src:"/assets/ffa-editorial/arena1-rift.webp",alt:"",width:"1760",height:"839"'
first='src:"/assets/ffa-editorial/arena1-no-allies.webp",alt:"NO ALLIES. · Slash, TankJr, Klesk",width:"1850",height:"617"'.encode()
assert js.count(needle)==1
js=js.replace(needle,first,1)
name=("main-ffa-club-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
styles=re.findall(rb'<style id="ffa-club-hero">[^<]+</style>',source.read_bytes())
assert len(styles)==1 and html.count(b"</head>")==1
old=b'src="/assets/ffa-editorial/arena1-rift.webp" width="1760" height="839" style="width:100%;max-width:1080px;height:auto" alt=""'
new='src="/assets/ffa-editorial/arena1-no-allies.webp" width="1850" height="617" style="width:100%;max-width:1080px;height:auto" alt="NO ALLIES. · Slash, TankJr, Klesk"'.encode()
assert html.count(old)==1
html=html.replace(old,new,1).replace(b"</head>",styles[0]+b"\n</head>",1).replace(prev,name,1)
def put(path,data,check=False):
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".js" if check else "",delete=False) as f:
        f.write(data); tmp=Path(f.name)
    try:
        if check:subprocess.run(["/opt/homebrew/bin/node","--check",str(tmp)],check=True)
        tmp.chmod(0o644); os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
put(root/"assets/ffa-editorial/arena1-no-allies.webp",blob)
put(root/"assets/ffa-home"/name.decode(),js,True)
put(entry,html)
print(name.decode())
