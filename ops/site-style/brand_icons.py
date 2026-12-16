"""Keep the same ARENA1 favicon in all published HTML documents."""
from pathlib import Path
import re
import sys

def replace_favicons(text: str) -> str:
    links = (
        '<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48 64x64">\n'
        '<link rel="icon" href="/assets/branding/arena1-favicon.svg" type="image/svg+xml" sizes="any">\n'
        '<link rel="apple-touch-icon" href="/assets/branding/arena1-touch-icon.png" sizes="180x180">\n'
    )
    def drop_match(m):
        rel = re.search(r'\brel\s*=\s*["\']([^"\']+)["\']', m.group(), re.I)
        return '' if rel and any(x in {'icon','apple-touch-icon','apple-touch-icon-precomposed'} for x in rel.group(1).lower().split()) else m.group()
    text=re.sub(r'<link\b[^>]*>',drop_match,text,flags=re.I)
    text,count=re.subn(r'</head>',lambda m:links+m.group(),text,count=1,flags=re.I)
    if count!=1:
        raise ValueError('HTML head not found')
    return text

if __name__=='__main__':
    Path(sys.argv[2]).write_text(replace_favicons(Path(sys.argv[1]).read_text()))
