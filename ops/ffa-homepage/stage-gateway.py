#!/usr/bin/env python3
"""Stage the root-only ARENA1 landing page for the Mac gateway."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("current_gateway", type=Path)
parser.add_argument("staged_gateway", type=Path)
args = parser.parse_args()
source = args.current_gateway.read_text()
needle = "    if(site.spa&&!extname(path))candidates.push(resolve(site.root,'index.html'));"
addition = "    if(site.id==='arena1'&&path==='/')candidates.unshift(resolve(site.root,'ffa-home.html'));"
if source.count(needle) != 1 or addition in source:
    raise SystemExit("Unexpected gateway source; refusing to guess")
with args.staged_gateway.open("x") as handle:
    handle.write(source.replace(needle, addition + "\n" + needle, 1))
