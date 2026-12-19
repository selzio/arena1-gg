"""Switch only the registration CTA on the live ARENA1 pages."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

INVITE = 'https://discord.gg/fGrjNUSkx'
V12 = 'assets/ffa-home/next-stage-v12.js'
V13 = 'assets/ffa-home/next-stage-v13.js'
BEFORE = 't.confirm:t.discord,discord(e),"cta discord"'
AFTER = 't.confirm:t.discord,e.phase==="registration"?"' + INVITE + '":discord(e),"cta discord"'

def changed(text, before, after):
    if text.count(after) == 1 and text.count(before) == 0:
        return text
    if text.count(before) != 1 or after in text:
        raise ValueError(f'Unexpected markup: {before}')
    return text.replace(before, after)

def commit(path, contents):
    fd, tmp = tempfile.mkstemp(prefix='.arena1-invite-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(contents)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('public',type=Path)
    p.add_argument('backup',type=Path)
    args=p.parse_args()
    home=args.root/'ffa-home.html'
    tournaments=args.root/'tournaments/index.html'
    new_home=changed(home.read_text(),V12,V13).encode()
    new_tournaments=changed(tournaments.read_text(),BEFORE,AFTER).encode()
    asset=(args.public/V13).read_bytes()
    shutil.copy2(home,args.backup/'ffa-home.html')
    shutil.copy2(tournaments,args.backup/'tournaments-index.html')
    commit(args.root/V13,asset)
    commit(home,new_home)
    commit(tournaments,new_tournaments)
