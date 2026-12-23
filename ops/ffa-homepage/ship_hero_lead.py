"""Ship the hero-caption removal without rebuilding unrelated FFA components."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

def put(path, payload, syntax=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".js" if syntax else "", delete=False) as f:
        tmp = Path(f.name)
        f.write(payload)
    try:
        if syntax:
            subprocess.run(["/opt/homebrew/bin/node", "--check", str(tmp)], check=True)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

root=Path(sys.argv[1])
source=Path(__file__).with_name("index.html").read_bytes()
style=re.findall(rb'<style id="ffa-hero-lead">[^<]+</style>', source)
assert len(style)==1
entry=root/"ffa-home.html"
html=entry.read_bytes()
old=b"main-ffa-rift-34b529a1e2b8.js"
assert html.count(old)==1 and b"/assets/ffa-home/next-stage-v3.js" in html
assert b'ffa-footer-space' in html and b'ffa-next-tone' in html and b'arena1-rift.webp' in html
js=(root/"assets/ffa-home"/old.decode()).read_bytes()
caption=b',(0,R.jsx)("figcaption",{children:t.shotCredit})'
assert js.count(caption)==1
js=js.replace(caption,b'',1)
js,n=re.subn(rb'shotCredit:"[^"]*",',b'',js)
assert n==2
new="main-ffa-lead-"+hashlib.sha256(js).hexdigest()[:12]+".js"
caption='<figcaption>ARENA1 · Турнирная обложка</figcaption>'.encode()
assert html.count(caption)==1 and html.count(b'</head>')==1 and b'ffa-hero-lead' not in html
html=html.replace(caption,b'',1).replace(b'</head>',style[0]+b"\n</head>",1)
put(root/"assets/ffa-home"/new,js,True)
put(entry,html.replace(old,new.encode(),1))
print(new)
