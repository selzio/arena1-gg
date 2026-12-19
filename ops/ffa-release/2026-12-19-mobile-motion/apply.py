from pathlib import Path
import sys

def page(text, home):
    light='/assets/arena1-unified/arena-site-light-v5.css'
    new_light='/assets/arena1-unified/arena-site-light-v6.css'
    old='next-stage-v14.js' if home else 'tournament-countdown-v2.js'
    new='next-stage-v15.js' if home else 'tournament-countdown-v3.js'
    defer=' defer' if home else ''
    old_tag=f'<script{defer} src="/assets/ffa-home/{old}"></script>'
    new_tag=''.join(f'<script{defer} src="{src}"></script>' for src in (
        '/assets/arena1-unified/arena-motion-v1.js',
        '/assets/ffa-home/flip-digits-v1.js',
        f'/assets/ffa-home/{new}',
    ))
    light_tag=f'<link rel="stylesheet" href="{light}">'
    updated_light=f'<link rel="stylesheet" href="{new_light}">\n<link rel="stylesheet" href="/assets/ffa-home/flip-digits-v1.css">'
    assert text.count(old_tag)==1 and text.count(light_tag)==1, 'Unexpected page version'
    return text.replace(old_tag,new_tag).replace(light_tag,updated_light)

if __name__=='__main__':
    source, output=map(Path,sys.argv[1:])
    for rel,home in (('ffa-home.html',True),('tournaments/index.html',False)):
        result=page((source/rel).read_text(),home)
        target=output/rel
        target.parent.mkdir(exist_ok=True,parents=True)
        target.write_text(result)
