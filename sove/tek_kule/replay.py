"""Validate a paired CAM folder against the stock-PC conversion. Never opens a port."""
import csv
import json
import math
import re
from pathlib import Path
from threading import Event
from corexy import Drive,Link,bounds,check,segments


def eye_margin(slope, version):
    """Centred wire radius 0.2, mm. V1C straight throat or V1D radiused throat."""
    cosine=1/math.hypot(1,slope)
    if version=="V1C":
        return (1-3.5*slope)*cosine-.2
    check(version=="V1D","Bilinmeyen göz")
    return 2.25*cosine-1.2-.2-.002


def parse(path,dual,expected=None,rates=None):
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
            if expected is not None:
                nominal=expected
                if dual and pts:
                    a,b=(math.dist(xy[j:j+2],pts[-1][j:j+2]) for j in (0,2))
                    check(max(a,b)>0,"Yinelenen hedef")
                    nominal*=math.hypot(a,b)/max(a,b)
                check(abs(f-nominal)<=.000501,f"{path.name} satır {n} F değeri planla uyuşmuyor")
            if rates is not None:rates.append(f)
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
    speed=float(meta["settings"]["feed"])
    check(1<=speed<=600,"Plan hızı geçersiz")
    kerf=float(meta["settings"]["kerf"])
    check(0<=kerf<=5,"Plan kanalı geçersiz")
    data=[]
    pulses=[]
    for num,st in enumerate(rows,1):
        check(st["num"]==num,"Sıralama uyuşmuyor")
        for sub,axes in (("01_XZUW","XZUW"),("02_XZ_prova","XZ")):
            src=folder/sub/f"{num:03d}_{axes}.nc"
            hdr=f"; Operation {num} | {axes} | gap {gap:.3f} | kerf {kerf:.3f}"
            check(hdr in src.read_text(encoding="ascii").splitlines(),
                  f"{src.name} geçiş, kule aralığı veya kanal plandan farklı")
        rates=[]
        dual=parse(folder/"01_XZUW"/f"{num:03d}_XZUW.nc",True,speed,rates)
        single=parse(folder/"02_XZ_prova"/f"{num:03d}_XZ.nc",False,speed)
        durations=[60*math.dist(a,b)/f for a,b,f in zip(dual,dual[1:],rates[1:])]
        uniq=[]
        for p in dual:
            if not uniq or uniq[-1]!=p[:2]:uniq.append(p[:2])
        check(uniq==single,"İlk kule ve çift kule izi farklı")
        if not meta["layers"]:
            check(dual[0][:2]==dual[0][2:] and (not data or data[-1]["raw"][-1]==dual[0]),
                  "Küp parkı kuleler veya geçişler arasında farklı")
            check(len(dual)>=8 and dual[1]==dual[-2] and dual[2]==dual[-3],
                  "Küp giriş veya dönüş izi uyuşmuyor")
            check(all(abs((v[j+2]-v[j])-(dual[1][j+2]-dual[1][j]))<.00003
                      for v in dual[1:-1] for j in (0,1)), "Geçişte tel eğimi değişiyor")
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
                         max_error=max(errs),max_wire=length,stock=st["stock"],
                         segment_seconds=durations,feed=rates))
    allpts=[p for track in data for p in track["points"]]
    report=dict(title=meta["title"],gap=gap,rotation=meta["rotation"],passes=data,
                steps_per_mm=k,jogs=len(pulses),targets=len(allpts),
                limits=[(min(c),max(c)) for c in zip(*allpts)],
                peak_error=max(t["max_error"] for t in data),
                max_wire=max(t["max_wire"] for t in data),
                turns=[t["index"] for t in data if "çevir ve" in t["action"]])
    report["motion_s"]=sum(sum(t["segment_seconds"]) for t in data)
    report["eye_mm"]={v:[eye_margin(math.sqrt(max(0.,(t["max_wire"]/gap)**2-1)),v)
                          for t in data] for v in ("V1C","V1D")}
    report["blocked"]=[i+1 for i,x in enumerate(report["eye_mm"]["V1C"]) if x<=0]
    report["blocked_v1d"]=[i+1 for i,x in enumerate(report["eye_mm"]["V1D"]) if x<=0]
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
