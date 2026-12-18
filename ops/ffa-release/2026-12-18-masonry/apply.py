"""Install or roll back only the shared lighting reference on ARENA1."""
import argparse
import os
from pathlib import Path
import tempfile

p = argparse.ArgumentParser()
p.add_argument("root", type=Path)
p.add_argument("viewer", type=Path)
p.add_argument("stylesheet", type=Path)
p.add_argument("tile", type=Path)
p.add_argument("--rollback", action="store_true")
a = p.parse_args()
assets = a.root / "assets/arena1-unified"
files = [a.root / name for name in (
    "ffa-home.html", "tournaments/index.html", "index.html", "skill/demos/index.html",
    "skill/respawn-lab/index.html", "skill/trainer/index.html", "respawn-lab/index.html"
)] + [a.viewer]
old = b"/assets/arena1-unified/arena-site-light-v4.css"
new = b"/assets/arena1-unified/arena-site-light-v5.css"
writes = {} if a.rollback else {
    assets / "arena-site-light-v5.css": a.stylesheet.read_bytes(),
    assets / "arena1-wall-running-bond-v1.svg": a.tile.read_bytes(),
}
for path in files:
    data = path.read_bytes()
    assert data.count(old) + data.count(new) == 1 and b"<body data-arena-shell=" in data, path
    updated = data.replace(new, old) if a.rollback else data.replace(old, new)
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
