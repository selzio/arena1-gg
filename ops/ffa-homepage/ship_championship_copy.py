"""Deploy homepage cover and intro from this GitHub revision."""
import hashlib
import json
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
old = b"main-ffa-layout-7c5e139c7eb8.js"
assert html.count(old)==1 and b"next-stage-v3.js" in html and b"ffa-cover-frameless" in html
js = (root/"assets/ffa-home"/old.decode()).read_bytes()
old_ru = "Независимый чемпионат по Quake Live в режиме Free For All: до 32 игроков, групповой этап и финал.".encode()
new_ru = "Многоэтапный чемпионат по Quake Live в режиме Free For All".encode()
ru_literals = [m for m in re.findall(rb'lead:("[^"]*")',js) if json.loads(m).encode()==old_ru]
assert len(ru_literals)==1 and js.count(ru_literals[0])==html.count(old_ru)==1
old_en = b"An independent Quake Live Free For All championship for up to 32 players, with a group stage and a final."
assert js.count(old_en) == 1
js = js.replace(ru_literals[0],json.dumps(new_ru.decode(),ensure_ascii=True).encode(),1).replace(old_en,b"A multi-stage Quake Live Free For All championship",1)
new = ("main-ffa-copy-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
html = html.replace(old_ru,new_ru,1).replace(style(html,b"ffa-hero-lead"),style(source,b"ffa-hero-lead"),1)
put(root/"assets/ffa-home"/new.decode(),js,True)
put(entry,html.replace(old,new,1))
print(new.decode())
