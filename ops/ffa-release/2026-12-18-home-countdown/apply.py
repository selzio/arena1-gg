"""Replace the homepage stats strip with the schedule-driven countdown."""
import argparse
import os
from pathlib import Path
import tempfile
import re

parser=argparse.ArgumentParser()
parser.add_argument("root",type=Path)
parser.add_argument("public",type=Path)
parser.add_argument("--rollback",action="store_true")
a=parser.parse_args()
page=a.root/"ffa-home.html"
release=(("assets/ffa-home/main-ffa-hud-v3.js","assets/ffa-home/main-ffa-landing-v4.js"),("assets/ffa-home/next-stage-v8.js","assets/ffa-home/next-stage-v9.js"))
fallback='<dl class="stats" aria-label="Параметры матча"><div><dt>участника</dt><dd aria-label="До 32"><span class="ffa-stat-number">32</span></dd></div><div><dt>Фраглимит</dt><dd aria-label="55 фрагов"><span class="ffa-stat-number">55</span></dd></div><div><dt>Таймлимит</dt><dd aria-label="15 минут"><span class="ffa-stat-number">15</span></dd></div></dl>'
marker='<!-- arena-home-static-stats -->'

def write(path,data):
    if path.exists() and path.read_bytes()==data: return
    fd,tmp=tempfile.mkstemp(prefix=".arena-home-countdown-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream: stream.write(data)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

data=page.read_text()
for old,new in release:
    if a.rollback: old,new=new,old
    assert data.count(old)+data.count(new)==1,old
    data=data.replace(old,new)
    write(a.root/new,(a.public/new).read_bytes())
if a.rollback:
    data=data.replace(marker,fallback)
elif marker not in data:
    data,n=re.subn(r'<dl class="stats" aria-label="Параметры матча">.*?</dl>',marker,data,count=1,flags=re.S)
    assert n==1
write(page,data.encode())
