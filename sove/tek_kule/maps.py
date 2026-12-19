"""Local drawing routines for the rotatable viewer and workshop maps."""
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageColor

INK="#15334a"
TEAL="#087c79"
PAPER="#edf3f7"
COLORS=["#258684","#efbc48","#e56e32","#b93646","#794eae"]

def rotation(axis,deg):
    i="XYZ".index(axis)
    a=np.radians(deg)
    m=np.eye(3)
    j,k=(i+1)%3,(i+2)%3
    m[j,j]=m[k,k]=np.cos(a)
    m[j,k]=-np.sin(a)
    m[k,j]=np.sin(a)
    return m


@lru_cache(maxsize=80)
def font(size,bold=False):
    for f in (("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
              ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")):
        try:return ImageFont.truetype(f,size)
        except OSError:pass
    return ImageFont.load_default()


def heat(value,blocked,target):
    return np.where(blocked,4,np.where(value<=.02,0,np.where(
        value<=target/2,1,np.where(value<=target,2,3))))


def view(tri,w,h,yaw=14,pitch=18,amount=None,blocked=None,target=.30,bg=PAPER):
    image=Image.new("RGB",(w,h),bg)
    draw=ImageDraw.Draw(image)
    mat=rotation("X",pitch)@rotation("Z",yaw)
    q=tri@mat.T
    # View from negative Y. Keep the long axis horizontal in the front preset.
    b=q[:,:,[0,2]]
    mn,mx=b.min((0,1)),b.max((0,1))
    scale=min((w-54)/max(.01,mx[0]-mn[0]),(h-60)/max(.01,mx[1]-mn[1]))
    px=(b-(mn+mx)*.5)*[scale,-scale]+[w/2,h/2]
    n=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
    n=n/np.maximum(1e-12,np.linalg.norm(n,axis=1)[:,None])
    n*=np.where(n[:,1:2]>0,-1.,1.)
    light=np.clip(.71+n@np.array([-.12,-.17,.20]),.5,1)
    if amount is None:
        rgb=np.array([42,149,161])
    else:
        pal=np.array([ImageColor.getrgb(c) for c in COLORS])
        rgb=pal[heat(amount,blocked,target)]
        light=.55+.45*light
    color=(light[:,None]*rgb).astype(int).tolist()
    xy=np.rint(px).astype(int).reshape(-1,6).tolist()
    for i in np.argsort(-q[:,:,1].mean(axis=1)):
        draw.polygon(xy[i],fill=tuple(color[i]))
    for i,c in enumerate(("#cd4f48","#008075","#305ea6")):
        end=(38+22*mat[0,i],h-38-22*mat[2,i])
        draw.line((38,h-38,*end),c,3)
        draw.text((38+31*mat[0,i],h-38-31*mat[2,i]),"XYZ"[i],c,font(12,True),anchor="mm")
    return image,px.mean(axis=1)


def label(draw,x,y,text,size=23,color=INK,bold=False):
    draw.text((x,y),str(text),color,font(size,bold))


def heading(name,sub,target):
    img=Image.new("RGB",(1700,1180),"white")
    d=ImageDraw.Draw(img)
    d.rectangle((0,0,1700,122),INK)
    label(d,48,22,name[:78],37,"white",True)
    label(d,50,78,sub,22,"#bfe4e9")
    for j,txt in enumerate(("≤ 0,02 • bırak",f"≤ {target/2:.3f} • ince",f"≤ {target:.2f} • düzelt",
                            "Hedef üstü • incele","Erişim yok • dur")):
        x=50+328*j
        d.rounded_rectangle((x,150,x+25,175),radius=5,fill=COLORS[j])
        label(d,x+34,149,txt,20,INK,True)
    return img,d


def picks(xyz,dev,mask,n):
    valid=np.where(~mask & (dev>.02))[0]
    chosen=[]
    dist=max(1.,np.ptp(xyz,axis=0).max()*.09)
    for i in valid[np.argsort(-dev[valid])]:
        if all(np.linalg.norm(xyz[j]-xyz[i])>=dist for j in chosen):
            chosen.append(i)
        if len(chosen)>=n:break
    return chosen


def marker(d,p,i):
    x,y=p
    d.ellipse((x-15,y-15,x+15,y+15),fill=INK,outline="white",width=2)
    d.text((x,y),str(i),fill="white",font=font(17,True),anchor="mm")


def stock_map(data,path,title):
    mesh=data["mesh"]
    xyz=mesh.mean(1)-data["center"]+data["blank"]/2
    value,mask=data["amount"],data["blocked"]
    cfg=data["cfg"]
    img,d=heading(title+"   /   Küp yüzey kontrolü",
                  "mm    •    Ölçüler ilk küpün −X, −Y, −Z köşesinden    •    Dış normal boyunca örneklenmiş teorik fazlalık",cfg.target)
    ids=picks(xyz,value,mask,6)
    for j,(yaw,pitch) in enumerate([(12,23),(192,-23)]):
        pane,points=view(mesh,1000,410,yaw,pitch,value,mask,cfg.target)
        oy=218+447*j
        img.paste(pane,(40,oy))
        label(d,60,oy+14,("ÖN  /  ÜST","ARKA  /  ALT")[j],17,TEAL,True)
        direction=(rotation("X",pitch)@rotation("Z",yaw))[1]
        for num,i in enumerate(ids,1):
            if data["normals"][i]@direction<=0:
                marker(d,points[i]+[40,oy],num)
    label(d,1074,226,"Kontrol noktaları",31,INK,True)
    label(d,1074,279,"No       X            Y            Z            Pay (mm)",22,TEAL,True)
    for j,i in enumerate(ids):
        y=326+j*60
        label(d,1077,y,j+1,22,INK,True)
        for k,v in enumerate(xyz[i]):label(d,1140+110*k,y,f"{v:.2f}",21)
        label(d,1473,y,f"{value[i]:.3f}",23,COLORS[3] if value[i]>cfg.target else TEAL,True)
    if not ids:label(d,1074,326,"Erişilen yüzeylerde pay ≤ 0,02 mm.",21)
    label(d,1074,726,"İşlem kararı",27,INK,True)
    for j,line in enumerate(["Sarı ve turuncuda önce ölçün.",
                            "Kırmızı noktada yeniden kesimi değerlendirin.",
                            "Mor, kapalı veya örtülü bölgedir.",
                            "İç kanalı bu haritayla zımparalamayın.",
                            "Tüm örnekler Yuzey.csv dosyasındadır.",
                            f"Tam tel kanalı varsayımı  {cfg.kerf:.3f} mm"]):
        label(d,1074,785+44*j,line,21)
    label(d,48,1111,"Tahmin, kesim sonrası ölçümle doğrulanmalıdır. Renkler STL üçgenlerinin örnek noktalarına aittir. Görünmeyen yüzeyleri panelde döndürün.",20)
    img.save(path)


def part_map(data,p,path,name):
    cfg=data["cfg"]
    img,d=heading(name+f"   /   {p.start:.2f} – {p.end:.2f} mm",
                  f"{cfg.axis} yönünde    •    Kesit düzlemindeki fazlalık (mm)    •    X ve Z profilin ortak alt köşesinden    •    d parça başından",cfg.target)
    raw=np.vstack([a for _,a in p.residual])
    lo,hi=raw[:,:2].min(0),raw[:,:2].max(0)
    idx=int(np.argmax([max(a[:,2]) for _,a in p.residual]))
    for j,k in enumerate((0,idx,len(p.residual)-1)):
        station,cloud=p.residual[k]
        y=229+j*282
        d.rounded_rectangle((40,y,1030,y+255),12,PAPER)
        label(d,56,y+10,("A yüzü","En yüksek pay","B yüzü")[j]+f"    d = {station-p.start:.3f} mm",18,INK,True)
        s=min(885/(hi[0]-lo[0]),175/(hi[1]-lo[1]))
        pts=(cloud[:,:2]-(lo+hi)/2)*[-s,-s]+[532,y+147]
        colors=heat(cloud[:,2],cloud[:,2]<-.005,cfg.target)
        for i in np.argsort(colors):
            x,z=pts[i]
            d.ellipse((x-4,z-4,x+4,z+4),fill=COLORS[colors[i]])
        a=np.argmax(cloud[:,2])
        if cloud[a,2]>.02:marker(d,pts[a],j+1)
        label(d,1062,y+5,("A yüzü","En yüksek pay","B yüzü")[j],26,INK,True)
        label(d,1062,y+54,f"X {cloud[a,0]:.3f}    Z {cloud[a,1]:.3f}    d {station-p.start:.3f}",20)
        label(d,1062,y+96,f"Tahmini pay   {max(0,cloud[a,2]):.3f} mm",23,TEAL,True)
        label(d,1062,y+144,f"Eksik   {max(0,-cloud[:,2].min()):.3f} mm",20)
    label(d,48,1108,"Mor noktada malzeme eksik. Zımparalamayın. Tüm kesitler için Yuzey.csv dosyasını kullanın. Önce gerçek payı ölçün.",21)
    img.save(path)
