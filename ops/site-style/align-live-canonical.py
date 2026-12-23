"""Narrow compatibility patch for the older prebuilt ARENA1 tool bundle.

The regular source fix lives in src/components/Seo.tsx. This bridge permits a
metadata-only deployment without rebuilding the already-published tool code.
Only the verified old Seo URL expression may be patched; every other byte
remains in place and a new content-hashed output preserves the old bundle.
"""
import hashlib
from pathlib import Path
import re
import sys

site=Path(sys.argv[1])
originals=Path(sys.argv[2])
staged=Path(sys.argv[3])
assets=Path(sys.argv[4])
htmls={name:(originals/f'{name}.html').read_text() for name in ('demos','respawn-lab','trainer')}
srcs={re.search(r'src="(/assets/[^"]+\.js)"',doc)[1] for doc in htmls.values()}
assert len(srcs)==1
src=srcs.pop()
old=(site/src.lstrip('/')).read_bytes()
match=b'w=`${yf}${u==="/"?"":u}`'
replacement=b'w=`${yf}${u==="/"?"/":/^\\/skill\\/(?:demos|respawn-lab|trainer)\\/?$/.test(u)?u.replace(/\\/$/,"")+"/":u}`'
assert old.count(match)==1, 'The published Seo code changed; stop rather than patching the wrong bundle'
new=old.replace(match,replacement,1)
key=hashlib.sha256(new).hexdigest()[:16]
name=f'tools-canonical-{key}.js'
(assets/name).write_bytes(new)
for key,doc in htmls.items():
    url=f'https://arena1.gg/skill/{key}'
    assert doc.count(url+'"')>=2
    (staged/f'{key}.html').write_text(doc.replace(url+'"',url+'/"').replace(src,f'/assets/{name}',1))
print(name)
