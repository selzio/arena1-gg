"""Apply or roll back the homepage-only scoreboard style."""
import argparse
from pathlib import Path
import os
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("public", type=Path)
parser.add_argument("--rollback", action="store_true")
args = parser.parse_args()
asset = "assets/ffa-editorial/match-hud-v1.css"
anchor = '<link rel="stylesheet" href="/assets/arena1-unified/arena-site-light-v5.css">'
link = f'<link rel="stylesheet" href="/{asset}">'
page = args.root / "ffa-home.html"
old_bundle = "assets/ffa-home/main-ffa-responsive-v1.js"
bundle = "assets/ffa-home/main-ffa-hud-v1.js"
ru_sentence = ' Рейтинг нужен только для посева, а не для допуска к турниру.'

def write(path, data):
    fd, temp = tempfile.mkstemp(prefix=".arena-match-hud-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.chmod(temp, 0o644)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

before = page.read_text()
if before.count(anchor) != 1 or before.count(link) > 1:
    raise ValueError("Unexpected homepage markup")
assert before.count(old_bundle) + before.count(bundle) == 1
if args.rollback:
    after = before.replace(link + "\n", "").replace(bundle, old_bundle)
    after = after.replace("с близким FFA-рейтингом в QLStats.</li>", "с близким FFA-рейтингом в QLStats." + ru_sentence + "</li>")
else:
    for name in (asset, bundle):
        src = (args.public / name).read_bytes()
        dst = args.root / name
        if not dst.exists() or dst.read_bytes() != src:
            write(dst, src)
    after = before if link in before else before.replace(anchor, anchor + "\n" + link)
    after = after.replace(old_bundle, bundle).replace(ru_sentence, "")
if before != after:
    write(page, after.encode())
