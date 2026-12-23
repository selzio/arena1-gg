"""Show entry/warm-up and match time separately when a group has an assigned slot."""
import os
from pathlib import Path
import sys
import tempfile
p=Path(sys.argv[1])
s=p.read_text()
a='   box.append(el(detail?"h4":"h5",g.code==="FINAL"?t.final:t.group+" "+g.code),el("p",date(g.starts,t),"muted"),list(g.players,"chips"),'
b='''   const entry=Number.isFinite(g.join)&&Number.isFinite(g.starts)&&g.join<g.starts;
   box.append(el(detail?"h4":"h5",g.code==="FINAL"?t.final:t.group+" "+g.code));
   if(entry)box.append(el("p",(lang==="ru"?"Вход и разминка: ":"Join and warm-up: ")+date(g.join,t),"muted"));
   box.append(el("p",(entry?(lang==="ru"?"Начало матча: ":"Match starts: "):"")+date(g.starts,t),"muted"),list(g.players,"chips"),'''
if b not in s:
    if s.count(a)!=1:
        raise ValueError("Unexpected group schedule markup")
    fd,tmp=tempfile.mkstemp(prefix=".arena1-group-slots-",dir=p.parent)
    try:
        with os.fdopen(fd,"w") as f:
            f.write(s.replace(a,b))
        os.chmod(tmp,0o644)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
