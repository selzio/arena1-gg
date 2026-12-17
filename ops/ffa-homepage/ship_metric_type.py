"""Deploy the metric numerals without changing the production sections."""
import hashlib,os,re,subprocess,sys,tempfile
from pathlib import Path
root,source=Path(sys.argv[1]),Path(sys.argv[2]).read_bytes()
entry=root/"ffa-home.html"
html=entry.read_bytes()
prev=b"main-ffa-copy-f3e9bd27afb3.js"
assert html.count(prev)==1 and b"ffa-stage-editorial-layout" in html and b"championship-blocks-v1.css" in html
js=(root/"assets/ffa-home"/prev.decode()).read_bytes()
a=b'(0,R.jsx)("dd",{children:r})'
b=rb'(0,R.jsx)("dd",{children:r.split(/(\d+)/).map((s,i)=>i%2?(0,R.jsx)("span",{className:"ffa-stat-number",children:s},i):s)})'
assert js.count(a)==1
js=js.replace(a,b,1)
name=("main-ffa-metrics-"+hashlib.sha256(js).hexdigest()[:12]+".js").encode()
styles=re.findall(rb'<style id="ffa-metric-type">[^<]+</style>',source)
assert len(styles)==1 and html.count(b"</head>")==1
html,n=re.subn(rb'<dd>([^<]*?)(\d+)([^<]*?)</dd>',rb'<dd>\1<span class="ffa-stat-number">\2</span>\3</dd>',html)
assert n==3
html=html.replace(b"</head>",styles[0]+b"\n</head>",1).replace(prev,name,1)
for path,data in ((root/"assets/ffa-home"/name.decode(),js),(entry,html)):
    with tempfile.NamedTemporaryFile(dir=path.parent,suffix=".js" if path.suffix==".js" else "",delete=False) as f:
        f.write(data); tmp=Path(f.name)
    try:
        if path.suffix==".js":subprocess.run(["/opt/homebrew/bin/node","--check",str(tmp)],check=True)
        tmp.chmod(0o644);os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
print(name.decode())
