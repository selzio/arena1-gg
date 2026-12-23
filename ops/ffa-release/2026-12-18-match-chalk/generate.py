"""Draw distinct freehand chalk strokes with uneven pressure and exposed pits."""
from pathlib import Path
from urllib.parse import quote

marks = [
    [('M12 12 Q24 5 36 10 Q45 16 31 25 L23 28 Q39 28 40 35 Q42 46 27 53 Q16 57 10 52',5.1),
     ('M58 19 Q63 9 78 9 Q91 9 90 19 Q88 26 77 34 L59 49 Q75 45 93 49',5.5)],
    [('M41 9 L17 11 L13 31 Q28 22 37 29 Q45 37 33 49 Q23 58 11 52',5.4),
     ('M91 12 Q79 9 68 13 L65 30 Q78 24 88 29 Q98 35 87 48 Q78 57 63 53',5.6)],
    [('M17 23 Q25 17 32 9 L26 52 M13 54 Q26 51 39 52',5.0),
     ('M92 12 L69 11 L64 30 Q79 24 89 30 Q98 38 87 48 Q77 55 64 53',5.5)]
]
touches = [
    'M11 13Q21 8 28 9M35 32Q41 39 31 47M59 50Q71 47 82 48',
    'M17 10L37 8M34 30Q41 36 34 44M70 52Q83 53 89 44',
    'M31 10L27 29M18 54L33 53M65 30Q75 25 84 29'
]

def draw(pair, highlights, seed):
    core = "".join(f'<path d="{path}" stroke-width="{width}"/>' for path,width in pair)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 104 66">
    <defs><filter id="ragged" x="-.1" y="-.1" width="1.2" height="1.2">
      <feTurbulence type="fractalNoise" baseFrequency=".42 .53" numOctaves="2" seed="{seed}" result="paper"/>
      <feDisplacementMap in="SourceGraphic" in2="paper" scale="3.1" xChannelSelector="R" yChannelSelector="G"/>
    </filter><filter id="pits">
      <feTurbulence type="fractalNoise" baseFrequency=".63 .91" numOctaves="2" seed="{seed}"/>
      <feColorMatrix type="matrix" values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 6 -2.2"/>
    </filter><mask id="dry" mask-type="alpha" maskUnits="userSpaceOnUse" x="0" y="0" width="104" height="66">
      <rect width="104" height="66" filter="url(#pits)"/>
    </mask></defs>
    <g filter="url(#ragged)" fill="none" stroke="white" stroke-linejoin="round" stroke-linecap="round">
      <g opacity=".31">{core}</g>
      <g opacity=".93" mask="url(#dry)">{core}</g>
      <path d="{highlights}" stroke-width="1.55" opacity=".34"/>
    </g></svg>'''
    return 'url("data:image/svg+xml,' + quote(svg, safe="") + '")'

path = Path("public/assets/ffa-editorial/match-hud-v5.css")
s = path.read_text().split("/* inline chalk marks */")[0] + "/* inline chalk marks */\n"
for i,(pair,highlights) in enumerate(zip(marks,touches),1):
    s += f".ffa-stats > div:nth-child({i}){{--chalk-mark:{draw(pair,highlights,17+i*3)}}}\n"
path.write_text(s)
