"""Generate the inline SVG paint marks; no raster or font downloads."""
from pathlib import Path
from urllib.parse import quote

shapes = {
    "3":"M8 4H40L45 9V23L41 27L45 31V47L40 52H8L4 48V39H15V42H34V33H20V23H34V14H15V17H4V8Z",
    "2":"M8 4H40L45 9V22L16 42H45V52H4V36L34 17V14H15V19H4V8Z",
    "5":"M5 4H44V14H16V23H40L45 28V47L40 52H9L4 47V39H15V42H34V33H5Z",
    "1":"M9 13L24 4H34V42H45V52H9V42H22V17L9 24Z",
}

def paint(pair):
    glyph = "".join(f'<path transform="translate({x})" d="{shapes[digit]}"/>' for x,digit in zip((0,51),pair))
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -4 107 64">
    <defs>
      <filter id="edge" x="-.12" y="-.14" width="1.24" height="1.28">
        <feMorphology operator="dilate" radius="1.25"/>
        <feGaussianBlur stdDeviation="1.5"/>
      </filter>
      <linearGradient id="coat" x2="0" y2="1">
        <stop stop-color="white" stop-opacity=".86"/><stop offset=".54" stop-color="white" stop-opacity=".98"/>
        <stop offset="1" stop-color="white" stop-opacity=".77"/>
      </linearGradient>
      <g id="stencil">{glyph}</g>
    </defs>
    <use href="#stencil" fill="white" opacity=".36" filter="url(#edge)"/>
    <use href="#stencil" fill="url(#coat)"/>
    </svg>'''
    return 'url("data:image/svg+xml,' + quote(svg, safe="") + '")'

path = Path("public/assets/ffa-editorial/match-hud-v6.css")
s = path.read_text().split("/* inline paint stencils */")[0]
s += "/* inline paint stencils */\n"
for i, pair in enumerate(("32","55","15"),1):
    s += f".ffa-stats > div:nth-child({i}){{--spray-mask:{paint(pair)}}}\n"
path.write_text(s)
