"""Add deep links to the participant and schedule sections of a stage."""
import os
from pathlib import Path
import sys
import tempfile

REPL = [
    ('view.append(stageContent(e,t,true));requestAnimationFrame(scrollStageSection);', 'const card=el("article",undefined,"stage-tile");const panel=el("div",undefined,"stage-panel");panel.append(stageContent(e,t,true));card.append(panel);view.append(card);requestAnimationFrame(scrollStageSection);'),
    ('people.append(roster.children.length?', 'if(detail){people.id="players";people.style.scrollMarginTop="8rem"}\n people.append(roster.children.length?'),
    ('schedule.append(grid.children.length?', 'if(detail){schedule.id="schedule";schedule.style.scrollMarginTop="8rem"}\n schedule.append(grid.children.length?'),
    ('function render(){', 'let scrolledAnchor="";\nfunction scrollStageSection(){\n const anchor=location.hash.slice(1);\n if(anchor!==scrolledAnchor&&["players","schedule"].includes(anchor)){\n   const target=document.getElementById(anchor);\n   if(target){scrolledAnchor=anchor;target.scrollIntoView({block:"start"})}\n }\n}\nwindow.addEventListener("hashchange",()=>{scrolledAnchor="";scrollStageSection()});\nfunction render(){'),
    ('view.append(stageContent(e,t,true));','const card=el("article",undefined,"stage-tile");const panel=el("div",undefined,"stage-panel");panel.append(stageContent(e,t,true));card.append(panel);view.append(card);requestAnimationFrame(scrollStageSection);'),
    ('url(stage===null?undefined:stage));render()', 'url(stage===null?undefined:stage)+location.hash);render()'),
]

def patched(s):
    for old, new in REPL:
        if s.count(new)==1:
            continue
        if old.startswith("view.append(stageContent") and "requestAnimationFrame" in old and old not in s:
            continue
        if s.count(old)!=1:
            raise ValueError(f'Unexpected stage markup: {old}')
        s=s.replace(old,new)
    return s

if __name__=='__main__':
    p=Path(sys.argv[1])
    original=p.read_text()
    data=patched(original)
    if data!=original:
        fd,tmp=tempfile.mkstemp(prefix='.arena1-stage-links-',dir=p.parent)
        try:
            with os.fdopen(fd,'w') as f:
                f.write(data)
            os.chmod(tmp,0o644)
            os.replace(tmp,p)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
