"""Install or roll back the explicit frame-driven clock renderer."""
import argparse
from pathlib import Path
import os
import tempfile

p=argparse.ArgumentParser()
p.add_argument("root",type=Path)
p.add_argument("--rollback",action="store_true")
a=p.parse_args()
assets=a.root/"assets/ffa-home"
src=Path(__file__).parent
writes={}
for ext in ("css","js"):
    old,new=(f"flip-digits-v{v}.{ext}" for v in (2,3))
    if not a.rollback:writes[assets/new]=(src/new).read_bytes()
for name in ("ffa-home.html","tournaments/index.html"):
    path=a.root/name
    data=path.read_bytes()
    for ext in ("css","js"):
        old,new=(f"/assets/ffa-home/flip-digits-v{v}.{ext}".encode() for v in (2,3))
        assert data.count(old)+data.count(new)==1,path
        data=data.replace(new,old) if a.rollback else data.replace(old,new)
    if data!=path.read_bytes():writes[path]=data
temps={}
try:
    for path,data in writes.items():
        if path.is_file() and path.read_bytes()==data:continue
        fd,tmp=tempfile.mkstemp(prefix=".arena-flip-frame-",dir=path.parent)
        temps[path]=tmp
        with os.fdopen(fd,"wb") as f:f.write(data)
        os.chmod(tmp,0o644)
    for path,tmp in temps.items():os.replace(tmp,path)
finally:
    for tmp in temps.values():
        if os.path.exists(tmp):os.unlink(tmp)
print(f"Checked two shells; replaced {len(temps)} files.")
