"""Deploy the committed flat tools and lighter championship imagery."""
import argparse
from pathlib import Path
import os
import tempfile

P = argparse.ArgumentParser()
P.add_argument("root", type=Path)
P.add_argument("viewer", type=Path)
P.add_argument("public", type=Path)
P.add_argument("--rollback", action="store_true")
a = P.parse_args()
editorial = "/assets/ffa-editorial/"
old_img = editorial + "arena1-no-allies-wall-cutout.webp"
small = editorial + "no-allies-900-v1.webp"
hero_sizes = "(max-width: 700px) 300px, 1080px"
hero_srcset = f"{small} 900w, {old_img} 1850w"
noscript_old = f'<img src="{old_img}" width="1850"'
noscript_new = f'<img src="{old_img}" srcset="{hero_srcset}" sizes="{hero_sizes}" width="1850"'
head_old = '<script defer src="/assets/ffa-home/next-stage-v5.js"></script>'
head_new = (
    f'<link rel="preload" as="image" imagesrcset="{hero_srcset}" imagesizes="{hero_sizes}" fetchpriority="high">\n'
    '<script defer src="/assets/ffa-home/next-stage-v6.js"></script>'
)
tools = [a.root / name for name in ("index.html", "skill/demos/index.html", "skill/respawn-lab/index.html", "respawn-lab/index.html")] + [a.viewer]
pairs = {p: [("/assets/arena1-unified/arena-site-light-v5.css", "/assets/arena1-unified/arena-tool-flat-v1.css")] for p in tools}
pairs[a.root/"ffa-home.html"] = [(head_old, head_new), (noscript_old, noscript_new),
    ("/assets/ffa-home/main-ffa-join-795cde7d0562.js", "/assets/ffa-home/main-ffa-responsive-v1.js")]
tour = []
for label, crop, geom in [("upper","up","x=\"155\" y=\"0\" width=\"170\" height=\"116\""),
                          ("lower","down","x=\"1839\" y=\"604\" width=\"222\" height=\"120\"")]:
    end = f' preserveAspectRatio="none" clip-path="url(#tour-tape-{label})"'
    tour.append((f'<image href="{old_img}" width="2172" height="724"{end}',
                 f'<image href="{editorial}tourney-tape-{crop}-v1.webp" {geom}{end}'))
rip = f'{editorial}arena1-rift.webp'
tour.append((f'<img class="tour-shot" src="{rip}" alt=""',
             f'<img class="tour-shot" src="{rip}" srcset="{editorial}tournaments-rift-900-v1.webp 900w, {rip} 1760w" sizes="(max-width: 700px) 300px, 1080px" alt=""'))
maps = ("almost-lost", "campgrounds", "asylum", "blood-run")
for m in maps:
    tour.append((f"{editorial}{m}.jpg",f"{editorial}map-{m}-720-v1.webp"))
pairs[a.root/"tournaments/index.html"] = tour
named_assets = [f"assets/ffa-editorial/{name}-v1.webp" for name in (
    "tourney-tape-up","tourney-tape-down","no-allies-900","tournaments-rift-900",*(f"map-{m}-720" for m in maps)
)] + ["assets/ffa-home/main-ffa-responsive-v1.js", "assets/ffa-home/next-stage-v6.js",
      "assets/arena1-unified/arena-tool-flat-v1.css"]
writes = {} if a.rollback else {a.root/n:(a.public/n).read_bytes() for n in named_assets}
for path, edits in pairs.items():
    data = path.read_bytes().decode()
    src = data
    for old, new in edits:
        if a.rollback:
            old, new = new, old
        if new in data and old not in new:
            assert data.count(new) == 1 and old not in data, (path, old)
        elif old in new and new in data:
            assert data.count(new) == 1, (path, new)
        else:
            assert data.count(old) == 1, (path, old)
            data = data.replace(old,new,1)
    if src != data:
        writes[path] = data.encode()
temps = {}
try:
    for path, data in writes.items():
        if path.is_file() and path.read_bytes() == data:
            continue
        fd, tmp = tempfile.mkstemp(prefix=".arena-fast-images-", dir=path.parent)
        temps[path] = tmp
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
    for path, tmp in temps.items():
        os.replace(tmp,path)
finally:
    for tmp in temps.values():
        if os.path.exists(tmp): os.unlink(tmp)
assert all(path.read_bytes() == content for path, content in writes.items())
print(f"Checked {len(pairs)} shells; replaced {len(temps)} files.")
