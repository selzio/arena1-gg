"""Deploy the homepage without the separate map stat on the current Mac release."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

root=Path(sys.argv[1])
entry=root/"ffa-home.html"
html=entry.read_bytes()
old=b"main-ffa-single-d58a3e867dcd.js"
assert html.count(old)==1
js=(root/"assets/ffa-home"/old.decode()).read_bytes()
for item in (rb'["\u041A\u0430\u0440\u0442\u0430","Almost Lost"],',b'["Map","Almost Lost"],'):
    assert js.count(item)==1
    js=js.replace(item,b"",1)
name="main-ffa-three-"+hashlib.sha256(js).hexdigest()[:12]+".js"
assert html.count("<div><dt>Карта</dt><dd>Almost Lost</dd></div>".encode())==1
html=html.replace("<div><dt>Карта</dt><dd>Almost Lost</dd></div>".encode(),b"",1)
html=html.replace(b"</head>","<style id=\"ffa-three-stats\">.ffa-landing .ffa-stats{grid-template-columns:repeat(3,minmax(0,1fr))}.ffa-landing .ffa-stats div:nth-child(3){border-top:0;border-left:1px solid var(--ffa-line)}@media(max-width:420px){.ffa-landing .ffa-stats div{padding:.7rem .45rem}.ffa-landing .ffa-stats dt{font-size:.63rem;letter-spacing:.035em;overflow-wrap:anywhere}}</style>".encode()+b"\n</head>",1)
assert b'almost-lost.jpg' in html
def put(path,payload,is_js=False):
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".js" if is_js else ".html",delete=False) as f:
        tmp=Path(f.name);f.write(payload)
    try:
        if is_js: subprocess.run(["/opt/homebrew/bin/node","--check",str(tmp)],check=True)
        os.chmod(tmp,0o644);os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)
put(root/"assets/ffa-home"/name,js,True)
put(entry,html.replace(old,name.encode(),1))
print(name)
