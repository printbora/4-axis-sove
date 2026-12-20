"""Export separate dry-run, logical-coordinate jobs. No device I/O."""
from pathlib import Path
from datetime import datetime
import csv
import html
import json
import math
import numpy as np
from PIL import Image,ImageDraw
from maps import stock_map,part_map,label,INK,TEAL,PAPER
from geometry import require,within


def emit(op,cfg,dual):
    pts=op.code
    require(within(pts) and np.isfinite(pts).all(),"Geçersiz tel yolu.")
    lines=["; SOVE | DRY GEOMETRY ONLY | NOT STOCK MOTOR COMMANDS",
           "; Set indicated work coordinates before preview. No spindle.",
           f"; Operation {op.index} | XZ"+("UW" if dual else "")+
           f" | gap {cfg.towers:.3f} | kerf {cfg.kerf:.3f}",
           "G21 G90 G94","M5"]
    last=None
    for pt in np.round(pts,5):
        if last is not None and np.array_equal(last[:4 if dual else 2],pt[:4 if dual else 2]):
            continue
        feed=cfg.feed
        if dual and last is not None:
            a,b=np.linalg.norm((pt-last).reshape(2,2),axis=1)
            feed*=math.hypot(a,b)/max(a,b)
        row=f"G1 X{pt[0]:.5f} Z{pt[1]:.5f}"
        if dual:row+=f" U{pt[2]:.5f} W{pt[3]:.5f}"
        lines.append(row+f" F{feed:.3f}")
        last=pt
    return "\n".join(lines+["M5",""])


def coords(p):
    return "  ".join(f"{s}{v:.2f}" for s,v in zip("XZUW",p))


def route_image(op,cfg):
    im=Image.new("RGB",(1400,750),PAPER)
    d=ImageDraw.Draw(im)
    label(d,38,25,f"{op.index:02d}    /    {op.kind}   •   {op.group}",33,INK,True)
    label(d,40,78,"Köpük yüzlerinde tel izi    •    X sola, Z yukarı    •    Turuncu giriş ve aynı hattan geri çıkış",21)
    sx,sz,depth=op.stock
    for i,frac in enumerate([.5-depth/(2*cfg.towers),.5+depth/(2*cfg.towers)]):
        pts=op.code[:,:2]*(1-frac)+op.code[:,2:]*frac-[250,120]
        size=np.maximum(abs(pts).max(0),np.array([sx,sz])/2)
        scale=min(275/size[0],211/size[1])
        center=np.array([360+i*680,386])
        mapped=(pts*[-scale,-scale]+center).tolist()
        x,y=center
        label(d,x-255,130,("A yüzü  /  Kule 1","B yüzü  /  Kule 2")[i],23,TEAL,True)
        d.rectangle((x-sx*scale/2,y-sz*scale/2,x+sx*scale/2,y+sz*scale/2),"white",INK,2)
        d.line([tuple(p) for p in mapped],TEAL,4)
        first=0 if op.tip.startswith("Ayrı") else 2
        if first:
            d.line([tuple(p) for p in mapped[:3]],"#cc6621",5)
        for k,c in [(0,INK),(first,"#cc6621")]:
            x1,y1=mapped[k]
            d.ellipse((x1-7,y1-7,x1+7,y1+7),c)
    label(d,38,635,op.tip,21)
    label(d,38,684,"Başlangıç ve bitiş   "+coords(op.code[0])+" mm    •    Kule düzlemleri",23,INK,True)
    return im


def sequence(data):
    last=None
    for task in data["tasks"]:
        h,v,depth=task.orientation
        new=last is None or task.group!=last
        if data["parts"]:
            action="Yeni levhayı yerleştir" if new else "Levha sabit kalsın"
        elif not last:action="Küpü ortala"
        elif new:action="DUR • Küpü çevir ve yeniden merkezle"
        else:action="Küpü çevirmeden devam et"
        last=task.group
        k=0 if task.tip.startswith("Ayrı") else 2
        yield dict(num=task.index,name=task.group,action=action,
                   pose=f"{h} sola   /   {v} yukarı   /   {depth} ikinci kuleye",
                   kind=task.kind,stock=" × ".join(f"{x:.3f}" for x in task.stock),
                   station=[float(task.start),float(task.end)],
                   home=coords(task.code[0]),entry=coords(task.code[k]),tip=task.tip,
                   filename=f"{task.index:03d}_XZUW.nc",single=f"{task.index:03d}_XZ.nc",
                   map=(task.group+".png" if data["parts"] else "Zimpara.png"),
                   route=f"{task.index:03d}_Yol.png")


def export_job(data,folder,title,rotation,progress=lambda s:None):
    cfg=data["cfg"]
    base=Path(folder)/("Sove_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    base.mkdir(parents=True,exist_ok=False)
    steps=list(sequence(data))
    notes=data["notes"].copy()
    parts=data["parts"]
    from replay import eye_margin
    for version in ("V1C","V1D"):
        limit=[op.index for op in data["tasks"]
               if eye_margin(np.linalg.norm(op.code[:,:2]-op.code[:,2:],axis=1).max()/cfg.towers,version)<=0]
        if limit:
            notes.insert(0,f"{version} K01, Ø0,40 mm tel için sorunlu geçişler • "+", ".join(map(str,limit))+".")
    notes.insert(0,"Yalnız sanal prova. Isıl kanal ve yay kuvveti sahada ölçülmelidir.")
    if cfg.kerf<.4:
        notes.insert(0,"Ø0,40 mm tel için kanal yetersiz. Telin kendisi modele girebilir.")
    for sub in ("01_XZUW","02_XZ_prova","Harita"):
        (base/sub).mkdir()
    if parts:
        peak=max(p.excess for p in parts)
        miss=max(p.missing for p in parts)
        if miss>.005:notes.append(f"En yüksek eksik malzeme {miss:.3f} mm.")
    else:
        arr=data["amount"]
        peak=float(arr[~data["blocked"]].max(initial=0))
        if data["blocked"].any():
            notes.append("İç ve örtülü yüzeyler tamamlanmamıştır.")
    if peak>cfg.target:
        notes.append("Zımpara hedefi aşıldı. Kırmızı bölgelerde planı değiştirin.")
    progress("Yüzey örnekleri ve resimler kaydediliyor")
    with (base/"Yuzey.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f,delimiter=";")
        if parts:
            w.writerow(["Parça","Profil X","Profil Z","Parça başından mm","Kanal boyunca mm","Pay mm","İşlem"])
            for j,p in enumerate(parts,1):
                group=f"P{j:02d}"
                part_map(data,p,base/"Harita"/(group+".png"),group)
                for d,arr in p.residual:
                    for x,z,v in arr:
                        w.writerow([group,*[f"{a:.4f}" for a in (x,z,d-p.start,d,v)],
                                    "EKSİK" if v<-.005 else "İNCELE" if v>cfg.target else "ÖLÇ" if v>.02 else "BIRAK"])
        else:
            stock_map(data,base/"Harita/Zimpara.png",title)
            w.writerow(["Küp X","Küp Y","Küp Z","STL X","STL Y","STL Z","Normal pay mm","İşlem"])
            xyz=data["mesh"].mean(1)
            for p,r,v,b in zip(xyz-data["center"]+data["blank"]/2, xyz@rotation,arr,data["blocked"]):
                w.writerow([*[f"{a:.4f}" for a in (*p,*r)],"" if b else f"{v:.4f}",
                            "ERİŞİM YOK" if b else "İNCELE" if v>cfg.target else "ÖLÇ" if v>.02 else "BIRAK"])
    cards=[]
    for st,op in zip(steps,data["tasks"]):
        progress(f"Yol ve G-code   {op.index} / {len(steps)}")
        for mode,file,dual in [("01_XZUW","filename",True),("02_XZ_prova","single",False)]:
            (base/mode/st[file]).write_text(emit(op,cfg,dual),encoding="ascii")
        route_image(op,cfg).save(base/"Harita"/st["route"])
        cards.append("""<article><h2>{num:02d} · {action}</h2><b>{pose}</b>
        <p>{name} · {kind} · Blok {stock} mm<br>Park ve bitiş {home} mm<br>Kontur başlangıcı {entry} mm</p>
        <p>{tip}</p><img loading="lazy" src="Harita/{route}">
        <p><a href="01_XZUW/{filename}">Dört eksen</a> · <a href="02_XZ_prova/{single}">Kule 1 provası</a>
        · <a href="Harita/{map}">Zımpara haritası</a></p></article>""".format(**st))
    note="<br>".join(html.escape(a) for a in notes)
    rot=np.round(rotation,8).tolist()
    meta=dict(title=title,steps=steps,rotation=rot,notes=notes,target=cfg.target,
              settings=vars(cfg),layers=bool(parts),peak=peak)
    doc="""<!doctype html><html lang=tr><meta charset=utf-8><title>Söve | Operatör</title>
    <style>body{font:17px/1.55 'Segoe UI',sans-serif;max-width:930px;margin:36px auto;color:#133249;padding:14px}
    article{margin:25px 0;border-top:3px solid #13867d;break-inside:avoid}img{width:100%}h1,h2,a{color:#05645f}
    aside{background:#fff1d9;padding:16px} @media print{img{max-height:350px;object-fit:contain}}</style>"""
    doc+=f"""<h1>{html.escape(title)}</h1><p>{len(steps)} geçiş · {cfg.towers:g} mm kule aralığı · Tam kanal {cfg.kerf:g} mm
    · Hedef {cfg.target:g} mm · {cfg.feed:g} mm/dk</p>
    <aside>Isıtmasız geometrik önizleme. Dosyaları mevcut GRBL'ye doğrudan göndermeyin. XZ tek kulenin yolu,
    XZUW eşzamanlı kule koordinatlarıdır. İki klasör alternatif gösterimlerdir. Birlikte uygulanmaz.
    <br>{note}</aside><p>X sola, Z yukarı. Poz verilmiş modelin eksenlerini malzemeye önceden işaretleyin.
    Her yerleşimde malzeme merkezi X250 Z120 ve iki kule arasında ortada olmalı. Referansı kaybetmeyecek bir fikstür kullanın.
    Bağlama, kelepçeler ve atığın ayrılması simüle edilmez. Geçişler arasında teli tamamen çıkarıp durdurun.
    Gerekirse levhaları A yüzünden B yüzüne artan numara sırasıyla hizalayın. Harita değerlerini ölçmeden uygulamayın.</p>
    <a href="Yuzey.csv">Tüm ölçüm noktaları</a>"""
    if not parts:doc+='<img src="Harita/Zimpara.png">'
    (base/"Operator.html").write_text(doc+"".join(cards)+"</html>",encoding="utf8")
    (base/"Plan.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf8")
    return base,meta
