"""Generate the inline SVG paint marks; no raster or font downloads."""
from pathlib import Path
from urllib.parse import quote

shapes = {
    "3":"M4 4H39L45 10V22L40 27L45 32V46L39 52H4V42H33V33H17V23H33V14H4Z",
    "2":"M4 10L10 4H39L45 10V24L17 39V42H45V52H4V35L33 19V14H4Z",
    "5":"M5 4H44V14H17V23H39L45 29V46L39 52H4V42H33V33H5Z",
    "1":"M7 12L23 4H33V42H44V52H7V42H21V16L7 22Z",
}

def paint(pair):
    glyph = "".join(f'<path transform="translate({x})" d="{shapes[digit]}"/>' for x,digit in zip((0,51),pair))
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -4 107 64"><defs><filter id="spray" x="-.2" y="-.2" width="1.4" height="1.4"><feGaussianBlur stdDeviation="1.6"/></filter><filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".74" numOctaves="3" seed="19"/><feColorMatrix type="matrix" values="0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 3 -1.18"/></filter><mask id="cuts" maskUnits="userSpaceOnUse" x="-4" y="-4" width="107" height="64"><rect x="-4" y="-4" width="107" height="64" fill="white"/><path d="M24 3l4 0-4 12h-4zM26 22h4l-4 12h-4zM26 41h4l-4 12h-4zM75 3h4l-4 12h-4zM77 22h4l-4 12h-4zM77 41h4l-4 12h-4z"/></mask><mask id="paint" mask-type="alpha" maskUnits="userSpaceOnUse" x="-4" y="-4" width="107" height="64"><rect x="-4" y="-4" width="107" height="64" filter="url(#grain)"/></mask></defs><g fill="white" mask="url(#cuts)"><g opacity=".37" filter="url(#spray)">{glyph}</g><g opacity=".96" mask="url(#paint)">{glyph}</g><g opacity=".33">{glyph}</g></g></svg>'''
    return 'url("data:image/svg+xml,' + quote(svg, safe="") + '")'

path = Path("public/assets/ffa-editorial/match-hud-v3.css")
s = path.read_text().split("/* inline paint stencils */")[0]
s += "/* inline paint stencils */\n"
for i, pair in enumerate(("32","55","15"),1):
    s += f".ffa-stats > div:nth-child({i}){{--spray-mask:{paint(pair)}}}\n"
path.write_text(s)
