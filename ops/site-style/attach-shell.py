"""Attach the shared classic shell to exact ARENA1 documents, not other sites."""
from pathlib import Path
import argparse
import re
from brand_icons import replace_favicons

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("react", "viewer", "lab"))
parser.add_argument("source", type=Path)
parser.add_argument("target", type=Path)
args = parser.parse_args()
text = args.source.read_text()
if 'data-arena-shell=' in text:
    raise SystemExit("shell already installed")
text, heads = re.subn(r'(</head>)', '<link rel="stylesheet" href="/assets/arena1-unified/masthead-v2.css">\n<script defer src="/assets/arena1-unified/masthead-v1.js"></script>\n\\1', text, count=1, flags=re.I)
text, bodies = re.subn(r'<body(?=[\s>])', f'<body data-arena-shell="{args.mode}"', text, count=1, flags=re.I)
if (heads, bodies) != (1, 1):
    raise SystemExit("expected one HTML head and body")
args.target.parent.mkdir(parents=True, exist_ok=True)
args.target.write_text(replace_favicons(text))
