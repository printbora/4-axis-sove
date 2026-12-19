"""PC-side CoreXY for 7cbb3d5. The stock GRBL axes X and Z address Y and E0."""
import math
import re
import time
from dataclasses import dataclass

LIMIT=(500,240)
PATHS={
    "Kare 10 mm":[(10,0),(10,10),(0,10),(0,0)],
    "Çapraz 5 mm":[(5,5),(10,0),(0,0)],
    "Söve 22 × 10 mm":[(0,8),(3,8),(3,10),(6,10)]
        +[(6+4*math.sin(i*math.pi/16),6+4*math.cos(i*math.pi/16)) for i in range(1,9)]
        +[(14,6),(16,4),(19,4),(19,2),(22,2),(22,0),(0,0)]
}

def check(ok,msg):
    if not ok:
        raise ValueError(msg)

def board(info,settings,modal):
    check("[AXS:4:XZUW]" in info,"SÖVE XZUW kartı bulunamadı")
    opts=re.search(r'\[OPT:([^,\]]+)',info)
    check(opts and "C" not in opts[1],"COREXY kartta açık veya OPT eksik. Çift dönüşüm engellendi")
    check("M5" in modal.replace("]"," ").split(),"Isıtıcı kapalı durumu doğrulanamadı")
    data={int(a):float(b) for a,b in re.findall(r'(?m)^\$(\d+)=([\d.]+)',settings)}
    for n,v in {1:255,5:0,13:0,20:0,21:0,22:0}.items():
        check(data.get(n)==v, "$%d=%d bekleniyor. Ayar yazılmadı"%(n,v))
    for n in (100,101):
        check(20<=data.get(n,0)<=800,"Geçersiz GRBL ölçeği")
    check(0<=data.get(3,-1)<=15,"$3 yön maskesi eksik")
    return data

def status(line):
    check(line.startswith("<") and line.endswith(">"),"Durum satırı eksik")
    state,*fields=line[1:-1].split("|")
    d=dict(s.split(":",1) for s in fields if ":" in s)
    check(state in ("Idle","Jog"),"Kart durumu "+state)
    pos=tuple(map(float,d.get("MPos",d.get("WPos","")).split(",")))
    check(len(pos)==4 and all(math.isfinite(x) for x in pos),"Dört eksen okunamadı")
    fs=d.get("FS","").split(",")
    check(len(fs)>=2 and float(fs[1])==0 and not set(d.get("A",""))&set("SC"),
          "Isıtıcı kapalı durumu veya FS okunamadı")
    pins=set(d.get("Pn",""))
    check(not pins-set("XZ"),"Beklenmeyen giriş "+str(pins))
    return state,pins,pos

@dataclass(frozen=True)
class Drive:
    sx:float
    sz:float
    k:int
    rev_y:bool=False
    rev_e:bool=False
    swap:bool=False

    def motors(self,x,z):
        check(self.k in (40,80,160,320) and all(math.isfinite(a) for a in (x,z)),
              "Kasnak ölçeğini seçin")
        i,j=round(x*self.k),round(z*self.k)
        b,a=i+j,i-j
        if self.swap:
            b,a=a,b
        return (-b if self.rev_y else b,-a if self.rev_e else a)

    def jog(self,x,z):
        length=math.hypot(x,z)
        check(0<length<=2.001,"Tek hareket sınırı 2 mm")
        b,a=self.motors(x,z)
        check(b or a,"Bir adımdan kısa")
        u,v=b/self.sx,a/self.sz
        # Preserve 60 mm/min geometric feed in scaled controller coordinates.
        feed=60*math.hypot(u,v)/length
        return f"$J=G91 G21 X{u:.6f} Z{v:.6f} F{feed:.3f}",(u,v)

def logical_gcode(points):
    """Logical geometry only. This file is not the motor jog stream."""
    lines=["; SOVE V1C - CARTESIAN XZ - PREVIEW ONLY - DO NOT STREAM TO STOCK GRBL",
           "; Origin = current work point. X left, Z up. No heat.", "G21 G90 G94", "M5"]
    for x,z in [(0,0),*points]:
        check(math.isfinite(x) and math.isfinite(z),"Geçersiz koordinat")
        lines.append(f"G1 X{x:.4f} Z{z:.4f} F60")
    return "\n".join(lines+["M5",""])

def segments(targets,k):
    # Round absolute targets to avoid accumulating rounding error.
    x=z=0
    for u,v in targets:
        a,b=round(u*k),round(v*k)
        n=max(1,math.ceil(math.hypot(a-x,b-z)/(1.95*k)))
        ox,oz=x,z
        for i in range(1,n+1):
            tx,tz=round(ox+(a-ox)*i/n),round(oz+(b-oz)*i/n)
            if tx!=x or tz!=z:
                yield (tx-x)/k,(tz-z)/k
            x,z=tx,tz

def bounds(x,z,known):
    check(all(-.0001<=v<=m+.0001 for v,m in zip((x,z),LIMIT)) if known
          else max(abs(x),abs(z))<=30.0001, "Yazılım çalışma alanı dışında")

class Link:
    def __init__(self,port,log,stop,pause=None):
        self.pause=pause
        self.port,self.log,self.stop=port,log,stop

    def line(self,end):
        while time.monotonic()<end:
            check(not self.stop.is_set(),"Durduruldu")
            raw=self.port.readline()
            if raw:
                s=raw.decode("ascii","replace").strip()
                if not s:
                    continue
                check(not s.startswith(("error","ALARM","Grbl","[MSG:Reset")),s)
                return s
        raise TimeoutError("GRBL yanıt vermedi")

    def request(self,cmd):
        check(cmd in ("$I","$$","$G","M5") or
              re.fullmatch(r"\$J=G91 G21 X-?\d+\.\d{6} Z-?\d+\.\d{6} F\d+\.\d{3}",cmd),
              "Desteklenmeyen komut")
        self.log("> "+cmd)
        check(not self.stop.is_set(),"Durduruldu")
        self.port.write((cmd+"\n").encode("ascii"))
        t=time.monotonic()+4
        res=[]
        while True:
            line=self.line(t)
            if line=="ok":
                return "\n".join(res)
            res.append(line)

    def read(self):
        self.port.write(b"?")
        end=time.monotonic()+1.2
        while True:
            s=self.line(end)
            if s.startswith("<"):
                return status(s)

    def setup(self):
        info=self.request("$I")
        check("[AXS:4:XZUW]" in info,"SÖVE XZUW kartı doğrulanamadı")
        self.request("M5")
        self.settings=board(info,self.request("$$"),self.request("$G"))
        state,pins,self.last=self.read()
        check(state=="Idle","Kart boşta değil")
        return pins

    def idle(self):
        state,pins,pos=self.read()
        check(state=="Idle" and all(abs(a-b)<.0015 for a,b in zip(pos,self.last)),
              "Harici hareket veya konum değişikliği")
        return pins

    def move(self,drive,x,z):
        pins=self.idle()
        check(not pins or pins=={"X"} and x>0 and z==0 or pins=={"Z"} and z>0 and x==0
              or pins=={"X","Z"} and x>=0 and z>=0,"Limit aktif. Yalnız uzaklaşın")
        cmd,(u,v)=drive.jog(x,z)
        self.request(cmd)
        t=time.monotonic()+8
        while time.monotonic()<t:
            (self.pause or time.sleep)(.045)
            state,now,pos=self.read()
            check(not now-pins,"Limit teması. Hareket iptal edildi")
            pins=now
            if state=="Idle":
                diff=[a-b for a,b in zip(pos,self.last)]
                check(all(abs(a-b)<.0016 for a,b in zip(diff,(u,v,0,0))),
                      "GRBL konumu uyuşmuyor. Yön ve ölçeği denetleyin")
                self.last=pos
                self.log(f"X {x:+.4f}  Z {z:+.4f} mm   |   GRBL {pos}")
                return
        raise TimeoutError("Hareket zaman aşımı")
