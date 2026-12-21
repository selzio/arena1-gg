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
old = b"/assets/arena1-unified/masthead-mobile-v2.css"
new = b"/assets/arena1-unified/masthead-mobile-v3.css"
writes = {} if a.rollback else {assets / "masthead-mobile-v3.css": (src / "masthead-mobile-v3.css").read_bytes()}
motion = b'/assets/arena1-unified/arena-motion-v1.js'
for path in files:
    data = path.read_bytes()
    assert data.count(old) + data.count(new) == 1, path
    was_updated = new in data
    updated = data.replace(new, old) if a.rollback else data.replace(old, new)
    if path in (files[0], files[1]):
        defer = b' defer' if path == files[0] else b''
        tag = b'<script' + defer + b' src="' + motion + b'"></script>'
        end = b'<script' + defer + b' src="/assets/ffa-home/flip-digits-v1.js"></script>'
        assert data.count(tag) == (0 if was_updated else 1) and data.count(end) == 1, path
        updated = (updated.replace(end, tag + end) if was_updated else updated) if a.rollback else updated.replace(tag, b'')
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
