"""Install or roll back only the shared masthead references on ARENA1."""
import argparse
import os
from pathlib import Path
import tempfile

p = argparse.ArgumentParser()
p.add_argument("root", type=Path)
p.add_argument("viewer", type=Path)
p.add_argument("--rollback", action="store_true")
a = p.parse_args()
src = Path(__file__).parent
assets = a.root / "assets/arena1-unified"
files = [a.root / name for name in (
    "ffa-home.html", "tournaments/index.html", "index.html", "skill/demos/index.html",
    "skill/respawn-lab/index.html", "skill/trainer/index.html", "respawn-lab/index.html"
)] + [a.viewer]
old = b"/assets/arena1-unified/masthead-dark-v2.js"
new = b"/assets/arena1-unified/masthead-dark-v3.js"
base_css = b'<link rel="stylesheet" href="/assets/arena1-unified/masthead-v6.css">'
mobile_css = b'\n<link rel="stylesheet" href="/assets/arena1-unified/masthead-mobile-v1.css">'
writes = {}
if not a.rollback:
    writes.update({assets / name: (src / name).read_bytes() for name in
                   ("masthead-dark-v3.js", "masthead-mobile-v1.css")})
for path in files:
    data = path.read_bytes()
    assert data.count(old) + data.count(new) == 1 and data.count(base_css) == 1, path
    assert b"<body data-arena-shell=" in data, path
    assert data.count(mobile_css) == data.count(new), path
    updated = (data.replace(new, old).replace(mobile_css, b"") if a.rollback else
               data if new in data else data.replace(old, new).replace(base_css, base_css + mobile_css))
    if updated != data:
        writes[path] = updated
temps = {}
try:
    for path, data in writes.items():
        if path.is_file() and path.read_bytes() == data:
            continue
        fd, tmp = tempfile.mkstemp(prefix=".arena-mobile-menu-", dir=path.parent)
        temps[path] = tmp
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
    for path, tmp in temps.items():
        os.replace(tmp, path)
finally:
    for tmp in temps.values():
        if os.path.exists(tmp):
            os.unlink(tmp)
for path, data in writes.items():
    assert path.read_bytes() == data, path
print(f"Checked {len(files)} shells; replaced {len(temps)} files.")
