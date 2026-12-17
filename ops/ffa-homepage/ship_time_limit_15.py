"""Version the installed FFA homepage bundle after updating the match rules."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

def put(path, payload):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        staged = Path(f.name)
        f.write(payload)
    try:
        os.chmod(staged, 0o644)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)

def main(root):
    html_path = root / "ffa-home.html"
    html = html_path.read_bytes()
    old_name = b"main-CXDOI2QL.js"
    if html.count(old_name) != 1 or html.count("10 минут".encode()) != 2:
        raise ValueError("Unexpected previously published homepage")
    bundle = root / "assets/ffa-home" / old_name.decode()
    js = bundle.read_bytes()
    for needle in (b"10 minutes", rb"10 \u043C\u0438\u043D\u0443\u0442"):
        if js.count(needle) != 2:
            raise ValueError("Unexpected match rules in deployed bundle")
        js = js.replace(needle, b"15" + needle[2:])
    name = "main-ffa15-" + hashlib.sha256(js).hexdigest()[:12] + ".js"
    put(bundle.with_name(name), js)
    subprocess.run(["node", "--check", str(bundle.with_name(name))], check=True)
    put(html_path, html.replace(old_name, name.encode()).replace("10 минут".encode(), "15 минут".encode()))
    print(name)
if __name__ == "__main__":
    main(Path(sys.argv[1]))
