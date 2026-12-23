"""Install the shared ARENA1 swipe navigation, or restore the burger links."""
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
pairs = (
    ("masthead-dark-v3.js", "masthead-dark-v4.js"),
    ("masthead-mobile-v1.css", "masthead-mobile-v2.css"),
)
writes = {} if a.rollback else {assets / new: (src / new).read_bytes() for _, new in pairs}
for path in files:
    data = path.read_bytes()
    assert b"<body data-arena-shell=" in data, path
    versions = []
    for old, new in pairs:
        refs = [f"/assets/arena1-unified/{name}".encode() for name in (old, new)]
        versions.append(tuple(data.count(ref) for ref in refs))
    assert versions in ([(1, 0), (1, 0)], [(0, 1), (0, 1)]), (path, versions)
    updated = data
    for old, new in pairs:
        if a.rollback:
            old, new = new, old
        updated = updated.replace(f"/assets/arena1-unified/{old}".encode(),
                                  f"/assets/arena1-unified/{new}".encode())
    if updated != data:
        writes[path] = updated
temps = {}
try:
    for path, data in writes.items():
        if path.is_file() and path.read_bytes() == data:
            continue
        fd, tmp = tempfile.mkstemp(prefix=".arena-swipe-nav-", dir=path.parent)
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
