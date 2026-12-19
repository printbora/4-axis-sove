"""Single-tower Windows test console. No auto-connect or EEPROM writes."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
import os
import serial
from serial.tools.list_ports import comports
from corexy import Drive,Link,PATHS,segments,bounds,check,logical_gcode

LOG=Path(os.getenv("LOCALAPPDATA",Path.home()))/"SoveCoreXY"

class Panel:
    def __init__(self,root):
        self.root=root
        root.title("SÖVE   /   V1C     •     Tek kule CoreXY")
        root.configure(bg="#edf3f6")
        root.geometry("940x700")
        root.minsize(880,660)
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.bind("<Escape>",lambda e:self.halt())
        self.events=queue.Queue()
        self.stop=threading.Event()
        self.thread=None
        self.serial=None
        self.busy=False
        self.demo=True
        self.x=self.z=0
        self.known=False
        self.trace=[(0,0)]
        self.pins=set()
        self.verified=set()

        self.controls=[]

        self.settings={100:160,101:400,3:11}
        style=ttk.Style()
        style.theme_use("clam")
        style.configure(".",font=("Segoe UI",10),background="#edf3f6")
        style.configure("TButton",padding=(9,6),background="white")
        style.configure("TCombobox",fieldbackground="white")
        top=tk.Frame(root,bg="#112f43",padx=20,pady=13)
        top.pack(fill="x")
        tk.Label(top,text="SÖVE   /   TEK KULE",bg="#112f43",fg="white",font=("Segoe UI",15,"bold")).pack(side="left")
        self.badge=tk.Label(top,bg="#112f43",fg="#7ae3cf",font=("Segoe UI",11,"bold"))
        self.badge.pack(side="right")
        main=ttk.Frame(root,padding=14)
        main.pack(fill="both",expand=True)
        port=ttk.Frame(main)
        port.pack(fill="x")
        self.com=ttk.Combobox(port,width=14,state="readonly")
        self.com.pack(side="left")
        self.refresh()
        ttk.Button(port,text="Yenile",command=self.refresh).pack(side="left",padx=6)
        self.connectbtn=ttk.Button(port,text="Karta bağlan",command=self.connect)
        self.connectbtn.pack(side="left")
        self.cam_btn=ttk.Button(port,text="STL / Parçalı kesim",command=self.show_cam)
        self.cam_btn.pack(side="left",padx=6)
        self.pinlabel=ttk.Label(port)
        self.pinlabel.pack(side="right")
        row=ttk.Frame(main)
        row.pack(fill="x",pady=10)
        ttk.Label(row,text="İki motor için darbe/mm").pack(side="left")
        self.k=ttk.Combobox(row,width=6,state="readonly",values=("40","80","160","320"))
        self.k.set("160")
        self.k.pack(side="left",padx=5)
        self.k.bind("<<ComboboxSelected>>",lambda e:self.reset())
        self.opts=[]
        for txt in ("Y ters","E0 ters","Y ↔ E0 değiştir"):
            b=tk.BooleanVar()
            self.opts.append(b)
            btn=ttk.Checkbutton(row,text=txt,variable=b,command=self.reset)
            btn.pack(side="left",padx=7)
            self.controls.append(btn)
        self.scale=ttk.Label(row)
        self.scale.pack(side="right")
        wrap=ttk.Frame(main)
        wrap.pack(fill="x")
        left=ttk.Frame(wrap)
        left.pack(side="left",fill="both",expand=True)
        self.pos=ttk.Label(left,font=("Consolas",14,"bold"))
        self.pos.pack(anchor="w")
        self.cv=tk.Canvas(left,width=490,height=240,bg="#122f42",highlightthickness=0)
        self.cv.pack(fill="both",expand=True,pady=(8,2))
        self.cv.bind("<Configure>",lambda e:self.draw())
        ttk.Label(left,text="Gövde komutu   •   X sola, Z yukarı   •   Enkoder ölçümü yok").pack(anchor="w")
        right=ttk.Frame(wrap,padding=(16,0,0,0))
        right.pack(side="right")
        self.dist=ttk.Combobox(right,values=("0.25","0.5","1","2"),state="readonly",width=6)
        self.dist.set("0.25")
        ttk.Label(right,text="Hareket / mm").grid(row=0,column=0,columnspan=2,sticky="w")
        self.dist.grid(row=0,column=2,pady=5)
        for i,(label,x,z) in enumerate([("↖",1,1),("↑ Z+",0,1),("↗",-1,1),("← X+",1,0),
                                        ("DUR",0,0),("X− →",-1,0),("↙",1,-1),("↓ Z−",0,-1),("↘",-1,-1)]):
            if i==4:
                btn=tk.Button(right,text=label,command=self.halt,bg="#c64032",fg="white")
            else:
                btn=ttk.Button(right,text=label,width=8,command=lambda x=x,z=z:self.jog(x,z))
                self.controls.append(btn)
            btn.grid(row=1+i//3,column=i%3,padx=2,pady=2,sticky="nsew")
        self.zero=ttk.Button(right,text="Sağ altı kaydet  •  X ve Z basılı",command=self.origin)
        self.zero.grid(row=4,column=0,columnspan=3,sticky="ew",pady=4)
        self.controls.append(self.zero)
        self.shape=ttk.Combobox(right,state="readonly",values=list(PATHS),width=18)
        self.shape.current(0)
        self.shape.grid(row=5,column=0,columnspan=2,pady=5)
        btn=ttk.Button(right,text="Dene",command=self.profile)
        btn.grid(row=5,column=2)
        self.controls.append(btn)
        btn=ttk.Button(right,text="X–Z G-code kaydet  /  önizleme",command=self.export)
        btn.grid(row=6,column=0,columnspan=3,sticky="ew")
        self.controls.append(btn)
        self.ready=tk.BooleanVar()
        self.guard=ttk.Checkbutton(main,text="Isıtıcı fiziksel olarak ayrıldı. Düşey yük destekli. İki sürücünün adım ayarı ve hareket boşluğu kontrol edildi.",variable=self.ready)
        self.guard.pack(anchor="w",pady=7)
        self.state=ttk.Label(main,foreground="#005c58",font=("Segoe UI",10,"bold"),wraplength=875)
        self.state.pack(anchor="w")
        self.console=tk.Text(main,height=6,bg="white",fg="#163549",font=("Consolas",10),relief="flat",padx=8,pady=6,state="disabled")
        self.console.pack(fill="both",expand=True,pady=6)
        tk.Button(main,text="DUR   /   ESC      •      Hareketi iptal et ve bağlantıyı kapat",fg="white",bg="#b3352a",
                  font=("Segoe UI",11,"bold"),command=self.halt,relief="flat",pady=7).pack(fill="x")
        self.reset()
        root.after(40,self.tick)

    def show_cam(self):
        if not self.demo or self.busy:return
        try:
            from cam import launch
            launch(self.root)
        except ImportError:
            messagebox.showerror("Söve CAM","CAM bağımlılıklarını yüklemek için Sove-CAM.cmd dosyasını çalıştırın.")

    def export(self):
        if self.busy:return
        name=filedialog.asksaveasfilename(
            title="Yalnız önizleme • GRBL kartına doğrudan göndermeyin",
            initialfile="Profil-XZ.nc.txt",defaultextension=".txt",
            filetypes=[("Önizleme","*.txt"),("G-code","*.nc")])
        if name:
            try:
                Path(name).write_text(logical_gcode(PATHS[self.shape.get()]),encoding="ascii")
                self.log("X–Z dosyası kaydedildi. Stok GRBL'ye doğrudan göndermeyin. "+name)
            except OSError as exc:
                messagebox.showerror("Kayıt",str(exc))

    def refresh(self):
        if self.busy or not self.demo:return
        self.com["values"]=[p.device for p in comports()]
        self.com.set("")

    def log(self,text):
        msg=time.strftime("%H:%M:%S  ")+str(text)
        self.console.configure(state="normal")
        self.console.insert("end",msg+"\n")
        self.console.see("end")
        self.console.configure(state="disabled")
        try:
            LOG.mkdir(exist_ok=True)
            with (LOG/time.strftime("%Y-%m-%d.log")).open("a",encoding="utf8") as f:
                f.write(msg+"\n")
        except OSError:
            pass

    def draw(self):
        w,h=self.cv.winfo_width(),self.cv.winfo_height()
        self.cv.delete("all")
        if w<10:return
        pts=self.trace
        lx=min(p[0] for p in pts);hx=max(p[0] for p in pts)
        lz=min(p[1] for p in pts);hz=max(p[1] for p in pts)
        k=min((w-50)/max(12,hx-lx),(h-50)/max(12,hz-lz))
        def pt(x,z):return w/2+((lx+hx)/2-x)*k,h/2+((lz+hz)/2-z)*k
        for y in range(0,h,32):self.cv.create_line(0,y,w,y,fill="#1f4054")
        for x in range(0,w,32):self.cv.create_line(x,0,x,h,fill="#1f4054")
        if len(pts)>1:self.cv.create_line(*[pt(*p) for p in pts],fill="#4de1c0",width=3)
        x,y=pt(*pts[-1])
        self.cv.create_oval(x-5,y-5,x+5,y+5,fill="#ffc46d",outline="")
        self.cv.create_text(12,12,text="İz  /  otomatik ölçek",fill="white",anchor="nw")

    def update(self):
        self.badge.config(text="ÇEVRİMDIŞI PROVA" if self.demo else "KART  /  "+self.com.get())
        self.pos.config(text=f"X {self.x:7.3f}   Z {self.z:7.3f} mm  "+("sağ alt" if self.known else "göreli"))
        self.scale.config(text="GRBL  %g / %g    $3=%g"%(self.settings[100],self.settings[101],self.settings[3]))
        def state(key):return "BASILI" if key in self.pins else "test edildi" if key in self.verified else "—"
        self.pinlabel.config(text="Sağ X   "+state("X")+"       Alt Z   "+state("Z"))
        for b in self.controls+[self.guard]:
            b.configure(state="disabled" if self.busy else "normal")
        self.k.configure(state="disabled" if self.busy else "readonly")
        self.connectbtn.configure(state="disabled" if self.busy or not self.demo else "normal")
        self.cam_btn.configure(state="disabled" if self.busy or not self.demo else "normal")
        self.draw()

    def reset(self):
        self.known=False
        self.x=self.z=0
        self.trace=[(0,0)]
        self.ready.set(False)
        self.state.config(text="Göreli prova alanı ±30 mm. İlk deneme 0,25 mm. Kartta sağ ve alt anahtarı ayrı ayrı basıp bırakın.")
        self.update()

    def origin(self):
        if not self.demo and self.pins!=set("XZ"):
            self.state.config(text="Referans için iki anahtar da basılı olmalı. Otomatik homing yapılmaz.")
            return
        if not messagebox.askyesno("Referans","Gövde fiziksel olarak sağ altta mı?"):
            return
        self.reset()
        self.known=True
        self.state.config(text="Sağ alt sıfır • 500 × 240 mm. Anahtarlardan +X ve +Z ile ayrılın.")
        self.update()

    def connect(self):
        port=self.com.get()
        if self.busy or not self.demo or not port:return
        if not messagebox.askokcancel("Seri bağlantı",port+" açılırken kart sıfırlanabilir. Isıtıcıyı ayırın ve dikey yükü destekleyin. Diğer panelleri kapatın."):
            return
        self.stop=threading.Event()
        self.jobs=queue.Queue()
        self.busy=True
        self.demo=False
        self.com.configure(state="disabled")
        self.reset()
        self.state.config(text="Kart kimliği, ölçek ve ısıtıcı durumu okunuyor…")
        self.thread=threading.Thread(target=self.worker,args=(port,),daemon=True)
        self.thread.start()

    def worker(self,port):
        ser=None
        try:
            ser=serial.Serial(port,115200,timeout=.15,write_timeout=.4)
            self.serial=ser
            if self.stop.wait(2.5):return
            ser.reset_input_buffer()
            io=Link(ser,lambda s:self.events.put(("log",s)),self.stop)
            pins=io.setup()
            self.events.put(("connected",(io.settings,pins)))
            while not self.stop.is_set():
                try:
                    d,steps=self.jobs.get(timeout=.18)
                except queue.Empty:
                    self.events.put(("pins",io.idle()))
                    continue
                for x,z in steps:
                    if self.stop.is_set():break
                    io.move(d,x,z)
                    self.events.put(("point",(x,z)))
                self.events.put(("done",None))
        except Exception as e:
            self.events.put(("fault",str(e)))
        finally:
            if ser:
                try:ser.write(b"\x85")
                except Exception:pass
                ser.close()
            self.serial=None
            self.events.put(("closed",None))

    def halt(self):
        self.stop.set()
        if self.serial:
            try:self.serial.write(b"\x85")
            except Exception:pass
        if self.demo:self.busy=False
        self.state.config(text="İptal istendi. Fiziksel duruşu kontrol edin.")
        self.update()

    def close(self):
        self.halt()
        self.root.destroy()

    def jog(self,x,z):
        a=float(self.dist.get())
        self.run([(a*x,a*z)])

    def profile(self):
        pts=PATHS[self.shape.get()]
        if not self.demo and (self.pins or not messagebox.askyesno("Soğuk prova",
            "Tek adımla yönleri ve mesafeyi doğruladınız mı? +X yönünde 22 mm ve +Z yönünde 10 mm boş alan gerekir.")):
            return
        self.run(pts)

    def run(self,pts):
        if self.busy:return
        try:
            if not self.demo:
                check(self.ready.get(),"Mekanik kontrol kutusunu doğrulayın")
                check(self.verified==set("XZ"),"X ve Z anahtarlarını ayrı ayrı basıp bırakın")
            check(self.k.get() in ("40","80","160","320"),"Önce iki motor için gerçek darbe/mm değerini seçin")
            d=Drive(self.settings[100],self.settings[101],int(self.k.get()),*[b.get() for b in self.opts])
            steps=list(segments(pts,d.k))
            x,z=self.x,self.z
            for a,b in steps:
                x+=a;z+=b
                bounds(x,z,self.known)
                d.jog(a,b)
            if not steps:return
            self.busy=True
            self.state.config(text="Hareket işleniyor…")
            self.update()
            if self.demo:
                self.stop=threading.Event()
                self.preview(d,iter(steps),self.stop)
            else:
                self.jobs.put((d,steps))
        except Exception as e:
            self.state.config(text=str(e))

    def preview(self,d,it,stop):
        if stop.is_set():return
        p=next(it,None)
        if p is None:
            self.events.put(("done",None))
            return
        self.log("PROVA   "+d.jog(*p)[0])
        self.events.put(("point",p))
        self.root.after(70,lambda:self.preview(d,it,stop))

    def tick(self):
        while not self.events.empty():
            kind,v=self.events.get()
            if kind=="log":
                self.log(v)
                continue
            if kind=="connected":
                self.busy=False
                self.settings,self.pins=v
                self.k.set("")

                self.log(f"Kart {self.com.get()}  $100={self.settings[100]}  $101={self.settings[101]}  $3={self.settings[3]}")
                self.state.config(text="X ve Z anahtarlarını ayrı ayrı en az bir saniye basılı tutup bırakın.")
            elif kind=="pins":
                if len(self.pins)==1 and not v:self.verified.update(self.pins)
                self.pins=v
            elif kind=="point":
                self.x+=v[0];self.z+=v[1]
                self.trace.append((self.x,self.z))
            elif kind=="done":
                self.busy=False
                self.state.config(text="Tamamlandı. Cetvelle yön ve mesafeyi karşılaştırın.")
            elif kind=="fault":
                self.log(v)
                self.state.config(text="Bağlantı durdu • "+v)
            elif kind=="closed":
                self.busy=False
                self.demo=True
                self.pins.clear()
                self.verified.clear()
                self.ready.set(False)
                self.com.configure(state="readonly")
                self.k.set("160")
                self.known=False
                self.x=self.z=0
                self.trace=[(0,0)]
                self.settings={100:160,101:400,3:11}
            self.update()
        self.root.after(40,self.tick)

if __name__=="__main__":
    root=tk.Tk()
    Panel(root)
    root.mainloop()
