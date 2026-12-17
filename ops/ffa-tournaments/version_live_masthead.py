"""Pin shared masthead URLs in the generated Mac-hosted ARENA1 entrypoints."""
import os
import stat
import sys
import tempfile
from pathlib import Path

ASSETS = {
    b"/assets/arena1-unified/masthead-v1.js": b"865c50af",
    b"/assets/arena1-unified/masthead-v2.css": b"fb83a275",
}
ENTRYPOINTS = ("ffa-home.html", "index.html", "skill/demos/index.html",
    "skill/respawn-lab/index.html", "skill/trainer/index.html",
    "respawn-lab/index.html", "tournaments/index.html")

def version(body):
    for name, revision in ASSETS.items():
        old, new = name + b'"', name + b'?rev=' + revision + b'"'
        if body.count(old) == 1 and new not in body:
            body = body.replace(old, new, 1)
        elif body.count(new) != 1 or old in body:
            raise ValueError(f"Unexpected asset references: {name!r}")
    return body

def main(root):
    staged = []
    originals = []
    replaced = []
    for entry in ENTRYPOINTS:
        target = root / entry
        before = target.read_bytes()
        after = version(before)
        if after != before:
            originals.append((target, before))
            staged.append((target, after))
    with tempfile.TemporaryDirectory(prefix=".a1-masthead-", dir=root) as tmp:
        pairs = []
        for idx, (target, content) in enumerate(staged):
            new = Path(tmp) / str(idx)
            new.write_bytes(content)
            os.chmod(new, stat.S_IMODE(target.stat().st_mode))
            pairs.append((target, new))
        try:
            for target, new in pairs:
                os.replace(new, target)
                replaced.append(target)
        except OSError:
            for target, before in originals:
                if target in replaced:
                    target.write_bytes(before)
            raise
    print(f"Versioned masthead assets on {len(staged)} ARENA1 pages")

if __name__ == "__main__":
    main(Path(sys.argv[1]))
