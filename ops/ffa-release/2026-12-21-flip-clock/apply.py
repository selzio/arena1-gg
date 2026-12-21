"""Install a synchronized clock on the Home and Tournaments shells."""
import argparse
import os
from pathlib import Path
import tempfile

p=argparse.ArgumentParser()
p.add_argument("root",type=Path)
p.add_argument("--rollback",action="store_true")
a=p.parse_args()
common=[("flip-digits-v1.js","flip-digits-v2.js"),("flip-digits-v1.css","flip-digits-v2.css")]
pairs={"ffa-home.html":common+[("next-stage-v15.js","next-stage-v16.js")],
       "tournaments/index.html":common+[("tournament-countdown-v3.js","tournament-countdown-v4.js")]}
old_line=b"     if(e===nearest)addTournamentCountdown(label,e);\n"
next_line=b'     heading.append(label);const shot=stageMapImage(e,lang,"stage-map-thumb");if(shot)heading.append(shot);\n'
new_line=b"     if(e===nearest)addTournamentCountdown(heading,e);\n"
writes={}
for page,refs in pairs.items():
    path=a.root/page
    data=path.read_bytes()
    updated=data
    for old,new in refs:
        old,new=(f"/assets/ffa-home/{f}".encode() for f in (old,new))
        assert data.count(old)+data.count(new)==1,path
        if not a.rollback:
            asset=Path(new.decode()).name
            writes[a.root/new.decode().lstrip("/")]=Path(__file__).with_name(asset).read_bytes()
        updated=updated.replace(new,old) if a.rollback else updated.replace(old,new)
    if page.startswith("tournaments"):
        assert data.count(old_line)+data.count(new_line)==1 and data.count(next_line)==1,path
        if a.rollback and new_line in data:
            updated=updated.replace(new_line,b"").replace(next_line,old_line+next_line)
        if not a.rollback and old_line in data:
            updated=updated.replace(old_line,b"").replace(next_line,next_line+new_line)
    if updated!=data:writes[path]=updated
temps={}
try:
    for path,data in writes.items():
        if path.is_file() and path.read_bytes()==data:continue
        fd,tmp=tempfile.mkstemp(prefix=".arena-clock-",dir=path.parent)
        temps[path]=tmp
        with os.fdopen(fd,"wb") as f:f.write(data)
        os.chmod(tmp,0o644)
    for path,tmp in temps.items():os.replace(tmp,path)
finally:
    for tmp in temps.values():
        if os.path.exists(tmp):os.unlink(tmp)
print(f"Checked 2 pages; replaced {len(temps)} files.")
