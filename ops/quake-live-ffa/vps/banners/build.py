import io,sys,zipfile,re,xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import fitz
root=Path(sys.argv[1]); old=Path(sys.argv[2]); logo=(root/'brand.svg').read_text()
ns={'s':'http://www.w3.org/2000/svg'}
parsed=ET.fromstring(logo)
mark=ET.tostring(parsed.findall('s:g',ns)[0].findall('s:g',ns)[0],encoding='unicode')
# Draw the real SVG vector and keep the brand palette exactly (#F5F4F1 / #FF785F).
def render(svg,box,w,h):
    s=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{box}">{svg}</svg>'
    doc=fitz.open(stream=s.encode(),filetype='svg')
    p=doc[0]; pix=p.get_pixmap(matrix=fitz.Matrix(w/p.rect.width,h/p.rect.height),alpha=True)
    return Image.frombytes('RGBA',(pix.width,pix.height),pix.samples)
full=re.sub(r'^<svg[^>]*>|</svg>$','',logo.strip())
font_path='/System/Library/Fonts/Supplemental/Arial Bold.ttf'
BG='#101010'; coral='#FF785F'; white='#F5F4F1'
def place_logo(img, rect, markonly=False):
    x,y,w,h=rect;box='20 1 194 163' if markonly else '30 17 860 170'
    ratio=194/163 if markonly else 860/170
    rw=min(w,round(h*ratio));rh=min(h,round(w/ratio))
    pix=render(mark if markonly else full,box,rw,rh)
    img.paste(pix, (x+(w-rw)//2,y+(h-rh)//2),pix)
def center_text(draw,text,bounds,size):
    f=ImageFont.truetype(font_path,size)
    box=draw.textbbox((0,0),text,font=f); x,y,w,h=bounds
    draw.text((x+(w-(box[2]-box[0]))//2-box[0],y+(h-(box[3]-box[1]))//2-box[1]),text,fill=white,font=f)
sizes={'1x1':(2048,2048),'2x1':(2048,1024),'4x1':(2048,512),'8x1':(2048,256)}
images={}
for k,(w,h) in sizes.items():
    im=Image.new('RGB',(w,h),BG);draw=ImageDraw.Draw(im); margin=max(16,round(h*.04))
    draw.rectangle((margin,margin,w-margin-1,h-margin-1),outline='#383A40',width=max(2,round(h*.003)))
    draw.rectangle((margin+1,margin+1,w-margin-2,margin+max(4,round(h*.009))),fill=coral)
    if k=='1x1':
        place_logo(im,(int(w*.13),int(h*.10),int(w*.74),int(h*.63)),True)
        center_text(draw,'arena1.gg',(int(w*.08),int(h*.76),int(w*.84),int(h*.13)),int(h*.10))
    elif k=='2x1':
        place_logo(im,(int(w*.09),int(h*.14),int(w*.82),int(h*.51)))
        center_text(draw,'arena1.gg',(int(w*.08),int(h*.69),int(w*.84),int(h*.18)),int(h*.13))
    elif k=='4x1':
        place_logo(im,(int(w*.08),int(h*.12),int(w*.84),int(h*.57)))
        center_text(draw,'arena1.gg',(int(w*.08),int(h*.71),int(w*.84),int(h*.17)),int(h*.14))
    else:
        place_logo(im,(int(w*.045),int(h*.14),int(w*.59),int(h*.72)))
        center_text(draw,'arena1.gg',(int(w*.65),int(h*.12),int(w*.31),int(h*.75)),int(h*.42))
    images[k]=im
# Keep original material names, surface flags and adframe overlay; remove map-lightmap
# tint and animated overlaid character/text effects from the ad content only.
def transform_shader(txt):
    pos=0; out=[]; names=[]
    while True:
        m=re.search(r'(?m)^\s*(textures/(?:ad_content|ad_trim)/\S+)\s*\{',txt[pos:])
        if not m: break
        name=m.group(1); start=pos+m.end(); level=1; end=start
        while level:
            c=txt[end]; level+= (c=='{')-(c=='}');end+=1
        body=txt[start:end-1]
        stages=[]; spans=[]; j=0
        while True:
            b=body.find('{',j)
            if b<0:break
            e=body.find('}',b);assert e>=0;stages.append(body[b+1:e]);spans.append((b,e+1));j=e+1
        dirs=body
        for lo,hi in reversed(spans):dirs=dirs[:lo]+dirs[hi:]
        dirs=dirs.replace('_arena1.jpg','_arena1_hd.tga')
        if re.search(r'(?im)^\s*nopicmip\s*$',dirs) is None: dirs+='\n    nopicmip\n'
        matches=[re.search(r'map\s+(textures/ad_content/ad[1248]x1_arena1\.jpg)',x,re.I) for x in stages]
        found=[x.group(1) for x in matches if x];assert found,name
        tex=found[0].replace('_arena1.jpg','_arena1_hd.tga')
        frame=[x for x in stages if re.search(r'(?i)map\s+textures/ad_trim/',x)]
        out.append(name+'\n{\n'+ '\n'.join('    '+l.strip() for l in dirs.splitlines() if l.strip())+'\n    {\n        map '+tex+'\n        rgbGen identity\n    }\n'+''.join('    {\n'+ '\n'.join('        '+l.strip() for l in x.splitlines() if l.strip())+'\n    }\n' for x in frame)+'}\n')
        names.append(name);pos=end
    assert names;return '\n'.join(out),names
with zipfile.ZipFile(old) as z, zipfile.ZipFile(root/'arena1-wall-banners.pk3','w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as out:
    for k,im in images.items():
        b=io.BytesIO(); im.save(b,format='TGA'); out.writestr(f'textures/ad_content/ad{k}_arena1_hd.tga',b.getvalue())
    allnames=[]
    for name in z.namelist():
        if name.endswith('.shader'):
            changed,names=transform_shader(z.read(name).decode());out.writestr(name,changed.encode());allnames+=names
    assert len(allnames)==38,(len(allnames),allnames)
# Preview only, no in-game representation claim.
canvas=Image.new('RGB',(1280,1192),'#101010')
y=12
for k,w in [('1x1',330),('2x1',640),('4x1',1120),('8x1',1120)]:
    im=images[k];h=round(im.height*w/im.width);img=im.resize((w,h),Image.Resampling.LANCZOS)
    canvas.paste(img,((canvas.width-w)//2,y));y+=h+16
canvas=canvas.crop((0,0,1280,y));canvas.save(root/'preview.jpg',quality=97,subsampling=0)
canvas.thumbnail((1024,1024));canvas.save(root/'workshop-preview.jpg',quality=95,subsampling=0)
with zipfile.ZipFile(root/'arena1-wall-banners.pk3') as z:
    assert z.testzip() is None
    for k,dim in sizes.items():
        name=f'textures/ad_content/ad{k}_arena1_hd.tga';im=Image.open(io.BytesIO(z.read(name)));assert im.size==dim and im.mode=='RGB'
        print(k,im.size,'raw colors',im.getpixel((0,0)))
    print('38 stock target material names, no non-banner textures',len(z.namelist()),'files', (root/'arena1-wall-banners.pk3').stat().st_size)
