"""Deploy only the original A1 FFA second line, enlarged in the hero identity row."""
import hashlib,os,re,subprocess,sys,tempfile
from pathlib import Path
root=Path(sys.argv[1]); repo=Path(__file__).resolve().parents[2]
htmlfile=root/'ffa-home.html'; html=htmlfile.read_bytes()
old=b"main-ffa-club-82129390fc0d.js"; assert html.count(old)==1
assert b"masthead-v4.css" in html and b"arena1-no-allies.webp" in html
asset=(repo/'public/assets/ffa-brand/a1-ffa-hero-mark.svg').read_bytes()
js=(root/'assets/ffa-home'/old.decode()).read_bytes()
before=b'src:"/assets/ffa-brand/arena1-ffa-two-line.svg",alt:"ARENA1 FFA",width:"736",height:"278"'
after=b'src:"/assets/ffa-brand/a1-ffa-hero-mark.svg",alt:"A1 FFA",width:"426",height:"106"'
assert js.count(before)==1;js=js.replace(before,after,1)
name='main-ffa-a1hero-'+hashlib.sha256(js).hexdigest()[:12]+'.js'
style=re.findall(rb'<style id="ffa-hero-a1-mark">[^<]+</style>',(Path(__file__).with_name('index.html')).read_bytes())
assert len(style)==1 and html.count(b'<h1 id="hero">ARENA1 FFA</h1>')==1
html=html.replace(b'<h1 id="hero">ARENA1 FFA</h1>',b'<h1 id="hero">A1 FFA</h1>',1).replace(b'</head>',style[0]+b'\n</head>',1).replace(old,name.encode(),1)
def put(path,data,check=False):
 with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.js' if check else '',delete=False) as f:
  tmp=Path(f.name);f.write(data)
 try:
  if check: subprocess.run(['/opt/homebrew/bin/node','--check',str(tmp)],check=True)
  os.chmod(tmp,0o644);os.replace(tmp,path)
 finally:tmp.unlink(missing_ok=True)
put(root/'assets/ffa-brand/a1-ffa-hero-mark.svg',asset)
put(root/'assets/ffa-home'/name,js,True)
put(htmlfile,html)
print(name)
