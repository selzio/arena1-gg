import os
from pathlib import Path
import sys
import tempfile
p=Path(sys.argv[1])
s=p.read_text()
a='Группы пока не опубликованы.'
b='Группы пока не сформированы.'
assert (s.count(a),s.count(b)) in {(1,0),(0,1)}
if a in s:
    fd,tmp=tempfile.mkstemp(prefix='.arena1-group-copy-',dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f:f.write(s.replace(a,b))
        os.chmod(tmp,0o644)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
