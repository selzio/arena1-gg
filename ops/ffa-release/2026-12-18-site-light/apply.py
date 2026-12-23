"""Apply the shared ARENA1 lighting to the seven static shells and the separate viewer shell."""
import argparse, pathlib, os, tempfile, hashlib

p=argparse.ArgumentParser()
p.add_argument('arena_root',type=pathlib.Path)
p.add_argument('viewer_html',type=pathlib.Path)
p.add_argument('stylesheet',type=pathlib.Path)
args=p.parse_args()
root=args.arena_root
files=[root/name for name in ('ffa-home.html','tournaments/index.html','index.html','skill/demos/index.html','skill/respawn-lab/index.html','skill/trainer/index.html','respawn-lab/index.html')]+[args.viewer_html]
old=b'<link rel="stylesheet" href="/assets/ffa-editorial/arena-lighting-v5.css">'
new=b'<link rel="stylesheet" href="/assets/arena1-unified/arena-site-light-v1.css">'
masthead=b'<link rel="stylesheet" href="/assets/arena1-unified/masthead-v6.css">'
writes=[(root/'assets/arena1-unified/arena-site-light-v1.css',args.stylesheet.read_bytes())]
for path in files:
    html=path.read_bytes()
    assert html.count(masthead)==1 and b'<body data-arena-shell=' in html, path
    if new not in html:
        if old in html:
            assert html.count(old)==1, path
            html=html.replace(old,new,1)
        else:
            html=html.replace(masthead,masthead+b'\n'+new,1)
    writes.append((path,html))
temps=[]
try:
    for path,data in writes:
        fd,tmp=tempfile.mkstemp(prefix='.arena-shared-light-',dir=path.parent)
        temps.append((path,tmp))
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.chmod(tmp,0o644)
    for path,tmp in temps: os.replace(tmp,path)
finally:
    for path,tmp in temps:
        if os.path.exists(tmp): os.unlink(tmp)
for path,data in writes:
    assert path.read_bytes()==data
    print(hashlib.sha256(data).hexdigest(),path.name)
