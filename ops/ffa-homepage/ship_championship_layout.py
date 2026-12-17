"""Install the GitHub-reviewed ARENA1 layout and poster onto the existing static shells."""
import hashlib, os, re, subprocess, sys, tempfile
from pathlib import Path
root, source = map(Path, sys.argv[1:3])
dry = "--check" in sys.argv[3:]
home, tour = root/"ffa-home.html", root/"tournaments/index.html"
base_name=b"main-ffa-rocket-ec6e21b39bf9.js"
base=root/"assets/ffa-home"/base_name.decode()
old_art=b"arena1-no-allies-rocket.webp"
new_art=b"arena1-no-allies-ready.webp"
link=b'<link rel="stylesheet" href="/assets/ffa-editorial/championship-layout-v2.css">'
needle=b'<link rel="stylesheet" href="/assets/ffa-editorial/championship-blocks-v1.css">'
def replace(b, old, new):
    if b.count(old)!=1: raise ValueError("Expected one anchor: "+repr(old[:120]))
    return b.replace(old,new,1)
h = replace(home.read_bytes(),old_art,new_art)
assert b"masthead-v5.css" in h
h, n=re.subn(rb'<p class="lead">[^<]*</p>',b'',h)
assert n==1
h=replace(h,b"</head>",link+b"\n</head>")
js=replace(base.read_bytes(),old_art,new_art)
js, n=re.subn(rb'\(0,([A-Za-z_$][\w$]*)\.jsx\)\("div",\{className:"ffa-hero-details",children:\(0,\1\.jsx\)\("p",\{className:"ffa-lead",children:[\w$]+\.lead\}\)\}\),',b'',js)
assert n==1
version=("main-ffa-ready-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
h=replace(h,base_name,version)
t=replace(tour.read_bytes(),needle,needle+link)
t=replace(t,b'const info=summary(e,t,detail?"h2":null,"intro stage-info");',b'const info=summary(e,t,detail?"h2":null,"intro stage-info");\n if(!detail){info.firstElementChild.remove();info.firstElementChild.remove()} // phase and date are already in the stage header')
css=(source/"championship-layout-v2.css").read_bytes()
art=(source/"arena1-no-allies-ready.webp").read_bytes()
assert art[:4]==b"RIFF" and art[8:12]==b"WEBP"
def check_js(js):
    with tempfile.NamedTemporaryFile(suffix=".mjs") as f:
        f.write(js);f.flush()
        subprocess.run(["/opt/homebrew/bin/node","--check",f.name],check=True)
check_js(js)
for script in re.findall(rb"<script[^>]*>([^<]*(?:<(?!/script>)[^<]*)*)</script>",t):
    if script.strip():check_js(script)
def install(path,payload):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(payload);tmp=Path(f.name)
    try:
        tmp.chmod(0o644);os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)
if not dry:
    install(root/"assets/ffa-editorial/championship-layout-v2.css",css)
    install(root/"assets/ffa-editorial/arena1-no-allies-ready.webp",art)
    install(base.with_name(version.decode()),js)
    install(tour,t);install(home,h)
print(version.decode(),hashlib.sha256(art).hexdigest())
