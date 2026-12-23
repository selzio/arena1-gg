"""Deploy only the number labels of the three championship metrics."""
import hashlib,os,re,subprocess,sys,tempfile
from pathlib import Path
root=Path(sys.argv[1])
entry=root/"ffa-home.html"
old=entry.read_bytes()
prev=b"main-ffa-metrics-1be3b355ea16.js"
assert old.count(prev)==1 and b"ffa-metric-type" in old and b"ffa-stage-editorial-layout" in old
js=(root/"assets/ffa-home"/prev.decode()).read_bytes()
x=rb'(0,R.jsx)("dd",{children:r.split(/(\d+)/).map((s,i)=>i%2?(0,R.jsx)("span",{className:"ffa-stat-number",children:s},i):s)})'
y=rb'(0,R.jsx)("dd",{"aria-label":r,children:(0,R.jsx)("span",{className:"ffa-stat-number",children:r.match(/\d+/)?.[0]})})'
assert js.count(x)==1
js=js.replace(x,y,1)
name=("main-ffa-numbers-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
old,n=re.subn(rb'<dd>([^<]*)<span class="ffa-stat-number">(\d+)</span>([^<]*)</dd>',
              rb'<dd aria-label="\1\2\3"><span class="ffa-stat-number">\2</span></dd>',old)
assert n==3
for path,data in ((root/"assets/ffa-home"/name.decode(),js),(entry,old.replace(prev,name,1))):
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".js" if path.suffix==".js" else "",delete=False) as f:
        f.write(data); tmp=Path(f.name)
    try:
        if path.suffix==".js":subprocess.run(["/opt/homebrew/bin/node","--check",str(tmp)],check=True)
        tmp.chmod(0o644);os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
print(name.decode())
