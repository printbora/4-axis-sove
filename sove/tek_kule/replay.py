"""Validate a paired CAM folder against the stock-PC conversion. Never opens a port."""
import csv
import json
import math
import re
from pathlib import Path
from threading import Event
from corexy import Drive,Link,bounds,check,segments


def parse(path,dual):
    axes="XZUWF" if dual else "XZF"
    pts=[]
    state=0
    for n,line in enumerate(path.read_text(encoding="ascii").splitlines(),1):
        line=line.partition(";")[0].strip()
        if not line:continue
        if state==0 and line=="G21 G90 G94":
            state=1
        elif state==1 and line=="M5":
            state=2
        elif state==2 and line=="M5" and pts:
            state=3
        else:
            p=line.split()
            check(state==2 and p[0]=="G1" and "".join(v[0] for v in p[1:])==axes,
                  f"{path.name} satır {n} desteklenmeyen komut")
            check(all(re.fullmatch("[XZUWF][0-9]+(?:[.][0-9]+)?",v) for v in p[1:]),"Geçersiz sayı")
            *xy,f=[float(v[1:]) for v in p[1:]]
            check(.01<=f<=850,"Hız sınırı")
            for x,z in zip(xy[::2],xy[1::2]):bounds(x,z,True)
            pts.append(xy)
    check(state==3 and len(pts)>=4 and pts[0]==pts[-1],f"{path.name} park eksik")
    return pts


class DryBoard:
    """Minimal GRBL jog acknowledgement and position model in integer pulse counts."""
    def __init__(self,scales):
        self.scales=scales
        self.counts=[0,0]
        self.lines=[]
    def write(self,b):
        if b==b"?":
            x,z=[a/b for a,b in zip(self.counts,self.scales)]
            self.lines.append(f"<Idle|MPos:{x:.3f},{z:.3f},0,0|FS:0,0>")
        else:
            text=b.decode("ascii")
            check(text.startswith("$J=G91 G21 X") and not re.search("[UWM]",text),"Yasak hareket")
            for j,t in enumerate(text.split()[2:4]):
                self.counts[j]+=round(float(t[1:])*self.scales[j])
            self.lines.append("ok")
    def readline(self):
        return (self.lines.pop(0)+"\n").encode("ascii")


def run(folder,save=None,k=160):
    folder=Path(folder)
    meta=json.loads((folder/"Plan.json").read_text(encoding="utf8"))
    rows=meta["steps"]
    check(0<len(rows)<2000,"Plan boyutu geçersiz")
    gap=float(meta["settings"]["towers"])
    check(0<gap<=5000,"Geçersiz açıklık")
    data=[]
    pulses=[]
    for num,st in enumerate(rows,1):
        check(st["num"]==num,"Sıralama uyuşmuyor")
        dual=parse(folder/"01_XZUW"/f"{num:03d}_XZUW.nc",True)
        single=parse(folder/"02_XZ_prova"/f"{num:03d}_XZ.nc",False)
        uniq=[]
        for p in dual:
            if not uniq or uniq[-1]!=p[:2]:uniq.append(p[:2])
        check(uniq==single,"İlk kule ve çift kule izi farklı")
        tracks=[]
        errs=[]
        for side,s in enumerate(((160,400),(160,400))):
            head=2*side
            drive=Drive(*s,k)
            board=DryBoard(s)
            link=Link(board,lambda x:None,Event(),pause=lambda t:None)
            link.last=(0,0,0,0)
            ref=dual[0][head:head+2]
            track=[ref]
            for j,pt in enumerate(dual[1:],1):
                last=track[-1]
                dst=pt[head:head+2]
                for dx,dz in segments([(dst[0]-last[0],dst[1]-last[1])],k):
                    link.move(drive,dx,dz)
                    pulses.append([num,j,side+1,*drive.motors(dx,dz)])
                b,a=board.counts
                actual=[ref[0]+(b+a)/(2*k),ref[1]+(b-a)/(2*k)]
                bounds(*actual,True)
                errs.append(math.dist(actual,dst))
                track.append(actual)
            check(board.counts==[0,0],"Başlangıca dönüş hatası")
            tracks.append(track)
        actual=[x+y for x,y in zip(*tracks)]
        length=max(math.hypot(gap,x-u,z-w) for x,z,u,w in actual)
        data.append(dict(index=num,pose=st["pose"],action=st["action"],points=actual,raw=dual,
                         max_error=max(errs),max_wire=length,stock=st["stock"]))
    allpts=[p for track in data for p in track["points"]]
    report=dict(title=meta["title"],gap=gap,rotation=meta["rotation"],passes=data,
                steps_per_mm=k,jogs=len(pulses),targets=len(allpts),
                limits=[(min(c),max(c)) for c in zip(*allpts)],
                peak_error=max(t["max_error"] for t in data),
                max_wire=max(t["max_wire"] for t in data),
                turns=[t["index"] for t in data if "çevir ve" in t["action"]])
    report["blocked"]=[t["index"] for t in data
                       if 7*math.sqrt(max(0.,(t["max_wire"]/gap)**2-1))>2]
    if save:
        out=Path(save)
        out.mkdir(exist_ok=True,parents=True)
        (out/"Yollar.json").write_text(json.dumps(report,ensure_ascii=False),encoding="utf8")
        with (out/"Darbeler.csv").open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f,delimiter=";")
            w.writerow(["Geçiş","Hedef","Sanal kule","Y yuvası","E0 yuvası"])
            w.writerows(pulses)
    return report


if __name__=="__main__":
    import sys
    d=run(sys.argv[1],sys.argv[2])
    print({k:v for k,v in d.items() if k!="passes"})
