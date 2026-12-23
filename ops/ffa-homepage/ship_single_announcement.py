"""Publish the deduplicated homepage copy into the pinned Mac release."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

root=Path(sys.argv[1])
entry=root/"ffa-home.html"
html=entry.read_bytes()
old=b"main-ffa15-aeaba1a49bfb.js"
assert html.count(old)==1
s=(root/"assets/ffa-home"/old.decode()).read_text()
ru="Независимый чемпионат по Quake Live в режиме Free For All: до 32 игроков, групповой этап и финал."
en="An independent Quake Live Free For All championship for up to 32 players, with a group stage and a final."
def encoded(v):
    return re.sub(r"\\u([a-z0-9]{4})",lambda m:r"\u"+m[1].upper(),json.dumps(v,ensure_ascii=True))
s,n=re.subn(r'lead:"ARENA1 FFA[^"]+"',lambda m:"lead:"+encoded(en if "will take place" in m[0] else ru),s)
assert n==2
s,n=re.subn(r',\(0,R\.jsx\)\("div",\{className:"ffa-actions".*?children:t\.status\}\)',"",s)
assert n==1
s=s.encode()
bundle="main-ffa-single-"+hashlib.sha256(s).hexdigest()[:12]+".js"
def save(path,data,check=False):
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".js" if check else ".html",delete=False) as f:
        tmp=Path(f.name);f.write(data)
    try:
        if check: subprocess.run(["/opt/homebrew/bin/node","--check",str(tmp)],check=True)
        os.chmod(tmp,0o644);os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)
html,n=re.subn(rb'<p class="lead">ARENA1 FFA[^<]+</p><a href="https://discord\.gg/fGrjNUSkx">[^<]+</a><p class="status">[^<]+</p>',lambda m:('<p class="lead">'+ru+'</p><a href="/tournaments/">Актуальные этапы</a>').encode(),html)
assert n==1
save(root/"assets/ffa-home"/bundle,s,check=True)
save(entry,html.replace(old,bundle.encode()))
print(bundle)
