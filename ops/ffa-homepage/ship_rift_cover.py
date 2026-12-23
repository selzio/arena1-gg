"""Deploy the approved hero illustration to the pinned standalone FFA landing."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

def put(path, payload, syntax=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".js" if syntax else "", delete=False) as f:
        tmp=Path(f.name)
        f.write(payload)
    try:
        if syntax: subprocess.run(["/opt/homebrew/bin/node","--check",str(tmp)],check=True)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)

root=Path(sys.argv[1])
data=Path(sys.argv[2]).read_bytes()
assert data[:4]==b"RIFF" and data[8:12]==b"WEBP"
assert hashlib.sha1(b"blob "+str(len(data)).encode()+bytes([0])+data).hexdigest()==sys.argv[3]
entry=root/"ffa-home.html"
html=entry.read_bytes()
old=b"main-ffa-three-b7122d2ec71a.js"
assert html.count(old)==1
js=(root/"assets/ffa-home"/old.decode()).read_text()
old_image="/assets/ffa-editorial/almost-lost.jpg"
new_image="/assets/ffa-editorial/arena1-rift.webp"
j_old='src:"'+old_image+'",alt:"Almost Lost",width:"1920",height:"1080"'
j_new='src:"'+new_image+'",alt:"",width:"1760",height:"839"'
assert js.count(j_old)==1
js=js.replace(j_old,j_new,1)
def encoded(value):
    return re.sub(r"\\u([a-z0-9]{4})",lambda m:r"\u"+m[1].upper(),json.dumps(value,ensure_ascii=True)).replace(r"\u00B7",r"\xB7")
for before,after in (("Almost Lost · Кадр карты из Quake Live","ARENA1 · Турнирная обложка"),("Almost Lost · Quake Live map screenshot","ARENA1 · Tournament artwork")):
    key=encoded(before)
    assert js.count(key)==1
    js=js.replace(key,encoded(after),1)
js=js.encode()
asset="main-ffa-rift-"+hashlib.sha256(js).hexdigest()[:12]+".js"
assert html.count(old_image.encode())==1
html=html.replace(old_image.encode(),new_image.encode(),1)
html=html.replace(b'width="1920" height="1080" style="width:100%;max-width:1080px;height:auto" alt="Almost Lost"',b'width="1760" height="839" style="width:100%;max-width:1080px;height:auto" alt=""',1)
html=html.replace("Almost Lost · Кадр карты из Quake Live".encode(),"ARENA1 · Турнирная обложка".encode(),1)
html=html.replace(b"</head>","<style id=\"ffa-rift-cover\">@media(max-width:680px){.ffa-landing .ffa-cover .ffa-cover-shot{object-position:36% 45%}}</style>".encode()+b"\n</head>",1)
put(root/"assets/ffa-editorial/arena1-rift.webp",data)
put(root/"assets/ffa-home"/asset,js,True)
put(entry,html.replace(old,asset.encode(),1))
print(asset)
