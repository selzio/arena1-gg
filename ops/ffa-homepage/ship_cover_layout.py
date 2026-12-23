"""Deploy homepage cover and intro from this GitHub revision."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

def put(path, payload, syntax=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".js" if syntax else "", delete=False) as out:
        tmp = Path(out.name)
        out.write(payload)
    try:
        if syntax:
            subprocess.run(["/opt/homebrew/bin/node", "--check", str(tmp)], check=True)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

def style(data, name):
    matches = re.findall(rb'<style id="' + name + rb'">[^<]+</style>', data)
    assert len(matches) == 1, name
    return matches[0]

root, source = Path(sys.argv[1]), Path(sys.argv[2]).read_bytes()
entry = root/"ffa-home.html"
html = entry.read_bytes()
old = b"main-ffa-lead-8d20055f11cd.js"
assert html.count(old)==1 and b"next-stage-v3.js" in html
js = (root/"assets/ffa-home"/old.decode()).read_bytes()
inside = b']})]}),(0,R.jsxs)("div",{className:"ffa-hero-details",children:[(0,R.jsx)("p",{className:"ffa-lead",children:t.lead})]})]}),(0,R.jsx)("dl",{className:"ffa-stats"'
outside = b']})]})]}),(0,R.jsx)("div",{className:"ffa-hero-details",children:(0,R.jsx)("p",{className:"ffa-lead",children:t.lead})}),(0,R.jsx)("dl",{className:"ffa-stats"'
assert js.count(inside)==1
js = js.replace(inside,outside,1)
new = ("main-ffa-layout-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
html = html.replace(style(html,b"ffa-hero-lead"),style(source,b"ffa-hero-lead"),1)
if b'ffa-cover-frameless' not in html:
    html = html.replace(b'</head>',style(source,b"ffa-cover-frameless")+b'\n</head>',1)
assert b'ffa-footer-space' in html and b'ffa-next-tone' in html and b'arena1-rift.webp' in html
put(root/"assets/ffa-home"/new.decode(),js,True)
put(entry,html.replace(old,new,1))
print(new.decode())
