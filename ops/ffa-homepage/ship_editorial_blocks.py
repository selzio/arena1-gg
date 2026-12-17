from pathlib import Path
import sys,os,tempfile
root=Path(sys.argv[1]); backup=Path(sys.argv[2])
tag=b'<link rel="stylesheet" href="/assets/ffa-editorial/championship-blocks-v1.css">'
pairs=[(root/'ffa-home.html',b'</head>',tag+b'\n</head>'),(root/'tournaments/index.html',b'<style>',tag+b'\n<style>')]
stage=[]
for path,mark,replacement in pairs:
 data=path.read_bytes()
 assert data.count(mark)==1 and tag not in data
 stage.append((path,data,data.replace(mark,replacement,1)))
assert stage[1][2]==Path('ops/ffa-tournaments/index.html').read_bytes()
asset=root/'assets/ffa-editorial/championship-blocks-v1.css'
def put(path,data):
 with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
  temp=Path(f.name); f.write(data)
 try:
  os.chmod(temp,0o644); os.replace(temp,path)
 finally: temp.unlink(missing_ok=True)
backup.mkdir()
for i,(path,initial,_) in enumerate(stage):(backup/f"{i}.html").write_bytes(initial)
put(asset,Path('public/assets/ffa-editorial/championship-blocks-v1.css').read_bytes())
for path,_,payload in stage:put(path,payload)
