"""Install the check-in window next to the stage schedule and on the homepage."""
import argparse
import os
from pathlib import Path
import tempfile

V13="assets/ffa-home/next-stage-v13.js"
V14="assets/ffa-home/next-stage-v14.js"
WEB_FUNCTION='''function checkinWindow(e){
 if(!["registration","checkin"].includes(e.phase)||!Number.isFinite(e.checkin_until))return "";
 const end=new Date(e.checkin_until*1000), start=new Date(e.checkin_opens*1000);
 if(!Number.isFinite(end.getTime()))return "";
 const fmt=new Intl.DateTimeFormat(lang,{day:"numeric",month:"long",hour:"2-digit",minute:"2-digit"});
 const range=Number.isFinite(e.checkin_opens)&&start<end
   ? (typeof fmt.formatRange==="function"?fmt.formatRange(start,end):fmt.format(start)+" – "+fmt.format(end))
   : (lang==="ru"?"до ":"until ")+fmt.format(end);
 return (lang==="ru"?"Чек-ин: ":"Check-in: ")+range;
}
'''

def replaced(text,old,new):
    if text.count(new)==1:
        return text
    if text.count(old)!=1:
        raise ValueError(f"Unexpected stage layout: {old}")
    return text.replace(old,new)

def tournaments(s):
    s=replaced(s,"function date(s,t){",WEB_FUNCTION+"function date(s,t){")
    old=' schedule.append(grid.children.length?'
    s=replaced(s,old,' if(detail){const window=checkinWindow(e);if(window)schedule.append(el("p",window,"muted"))}\n'+old)
    old='     heading.append(label);'
    return replaced(s,old,'     const checkin=checkinWindow(e);if(checkin)label.append(el("span",checkin,"muted"));\n'+old)

def write(path,contents):
    fd,tmp=tempfile.mkstemp(prefix=".arena1-checkin-window-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(contents)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("public",type=Path)
    a=p.parse_args()
    home=a.root/"ffa-home.html"
    tour=a.root/"tournaments/index.html"
    new_home=replaced(home.read_text(),V13,V14)
    new_tour=tournaments(tour.read_text())
    write(a.root/V14,(a.public/V14).read_bytes())
    write(home,new_home.encode())
    write(tour,new_tour.encode())
