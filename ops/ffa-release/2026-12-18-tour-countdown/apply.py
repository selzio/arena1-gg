"""Add a published-stage countdown to the tournament list and detail page."""
import argparse
import os
from pathlib import Path
import tempfile

p=argparse.ArgumentParser()
p.add_argument("root",type=Path)
p.add_argument("public",type=Path)
p.add_argument("--rollback",action="store_true")
a=p.parse_args()
asset="assets/ffa-home/tournament-countdown-v1.js"
page=a.root/"tournaments/index.html"

def write(path,data):
    if path.exists() and path.read_bytes()==data:
        return
    fd,tmp=tempfile.mkstemp(prefix=".arena-tour-countdown-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def fresh_block():
    return '''
const tourCountdownFresh=(v,now=Date.now()/1000)=>Number.isFinite(v?.updated_at)&&now-v.updated_at<900;
const countdownPhases=new Set(["registration","checkin","published","scheduled"]);
function nearestCountdown(events){
 const now=Date.now()/1000;
 if(!tourCountdownFresh(data,now))return null;
 if(events.some(e=>["live","running"].includes(e.phase)||(["groups","final"].includes(e.phase)&&Number.isFinite(e.starts)&&e.starts<=now)))return null;
 return events.filter(e=>countdownPhases.has(e.phase)&&Number.isFinite(e.starts)&&e.starts>now&&e.starts<8.64e12).sort((a,b)=>a.starts-b.starts)[0]||null;
}
function addTournamentCountdown(target,event){
 const timer=window.arena1TournamentTimer?.mount(event.starts,lang,()=>data?.updated_at);
 if(timer)target.append(timer);
}
'''
changes=[
 ('<script src="/assets/arena1-unified/masthead-dark-v3.js"></script>',
  '<script src="/assets/arena1-unified/masthead-dark-v3.js"></script><script src="/'+asset+'"></script>'),
 ('function render(){renderFooter();',fresh_block()+'function render(){window.arena1TournamentTimer?.clear();renderFooter();'),
 (' if(stage!==null){\n   view.append(link(t.back,url(),"nav"));',
  ' const nearest=nearestCountdown(events);\n if(stage!==null){\n   view.append(link(t.back,url(),"nav"));'),
 ('document.title=copyField(e,"title")+" · ARENA1";view.append(stageContent(e,t,true));return',
  'document.title=copyField(e,"title")+" · ARENA1";view.append(stageContent(e,t,true));\n   if(e===nearest){const dateLine=view.querySelector(".stage-info > .muted");if(dateLine){const slot=el("div",undefined,"tour-countdown-slot");dateLine.after(slot);addTournamentCountdown(slot,e)}}return'),
 ('     heading.append(label);const shot=stageMapImage(e,lang,"stage-map-thumb");',
  '     if(e===nearest)addTournamentCountdown(label,e);\n     heading.append(label);const shot=stageMapImage(e,lang,"stage-map-thumb");'),
 ('changed=state!=="ready"||fingerprint!==previous;data=v;',
  'changed=state!=="ready"||fingerprint!==previous||tourCountdownFresh(data)!==tourCountdownFresh(v);data=v;')
]
data=page.read_text()
for before,after in changes:
    if a.rollback: before,after=after,before
    if after in data: continue
    assert data.count(before)==1,before
    data=data.replace(before,after,1)
if not a.rollback: write(a.root/asset,(a.public/asset).read_bytes())
write(page,data.encode())
