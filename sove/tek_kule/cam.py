"""STL preparation, offline operator cards and editable orientation."""
import json
import math
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

import numpy as np
from PIL import Image,ImageTk
from geometry import Setup,load_stl
from maps import view,rotation,INK,PAPER,TEAL
from stock import layer_plan,block_plan
from workshop import export_job


def horizontal(tri):
    i=int(np.argmax(np.ptp(tri,axis=(0,1))))
    return (np.eye(3),rotation("Z",-90),rotation("Y",90))[i]


class Cam:
    def __init__(self,win):
        self.win=win
        win.title("SÖVE CAM    /    STL ve operatör planı")
        win.configure(bg=PAPER)
        win.geometry(f"{min(win.winfo_screenwidth()-32,1220)}x{min(win.winfo_screenheight()-92,810)}")
        win.minsize(875,575)
        self.events=queue.Queue()
        self.busy=False
        self.raw=self.job=self.meta=self.folder=None
        self.R=np.eye(3)
        self.yaw,self.pitch=12,17
        self.zoom=1.
        self.track=None
        self.heat=False
        self.pos=0
        self.done=set()
        self.lock=[]
        self.photo=None
        win.protocol("WM_DELETE_WINDOW",self.close)
        f=tk.Frame(win,bg=INK,padx=14,pady=10)
        f.pack(fill="x")
        tk.Label(f,text="SÖVE   /   CAM",bg=INK,fg="white",font=("Segoe UI",15,"bold")).pack(side="left")
        self.header=tk.Label(f,text="STL  •  mm",bg=INK,fg="#91e6d8",font=("Segoe UI",11,"bold"))
        self.header.pack(side="right")
        self.status=tk.Label(win,bg="#d5e7eb",fg=INK,anchor="w",padx=13,pady=7,wraplength=860,
                             font=("Segoe UI",10),text="STL açın. Fareyle döndürün, tekerlekle yakınlaştırın. Kamera hareketi kesimi değiştirmez.")
        self.status.pack(side="bottom",fill="x")
        self.nb=ttk.Notebook(win)
        self.nb.pack(fill="both",expand=True,padx=8,pady=6)
        setup=ttk.Frame(self.nb)
        self.guide=ttk.Frame(self.nb)
        self.nb.add(setup,text="  01    Model ve kesim yönü  ")
        self.nb.add(self.guide,text="  02    Operatör adımları  ",state="disabled")
        left=ttk.Frame(setup,padding=6)
        left.pack(side="left",fill="both",expand=True)
        right=ttk.Frame(setup,padding=7)
        right.pack(side="right",fill="y")
        def button(parent,text,cmd):
            b=ttk.Button(parent,text=text,command=cmd)
            b.pack(side="left",padx=2)
            return b
        row=ttk.Frame(left)
        row.pack(fill="x")
        button(row,"STL aç",self.open)
        button(row,"Yatay yatır",lambda:self.pose("H"))
        button(row,"Orijinal",lambda:self.pose("I"))
        button(row,"Ön",lambda:self.camera(0,0))
        button(row,"3B",lambda:self.camera(15,24))
        self.dim=ttk.Label(left,text="Model seçilmedi",font=("Segoe UI",10,"bold"))
        self.dim.pack(anchor="w",pady=7)
        self.canvas=tk.Canvas(left,width=340,height=250,highlightthickness=0,bg=PAPER)
        self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda e:self.paint())
        self.canvas.bind("<ButtonPress-1>",lambda e:setattr(self,"track",(e.x,e.y)))
        self.canvas.bind("<B1-Motion>",self.drag)
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.legend=tk.Label(left,text="Kamera   •   Sürükle ve yakınlaştır",bg=PAPER,fg=INK,pady=5)
        self.legend.pack(fill="x")
        row=ttk.Frame(left)
        row.pack(fill="x",pady=5)
        ttk.Label(row,text="Parçayı çevir").pack(side="left")
        self.deg=tk.StringVar(value="90")
        ttk.Entry(row,width=5,textvariable=self.deg).pack(side="left",padx=3)
        for a in "XYZ":
            for s in (-1,1):
                b=button(row,a+("−" if s<0 else "+"),lambda a=a,s=s:self.pose(a,s))
                b.config(width=3)
        self.rotatehint=ttk.Label(left,text="X, Y, Z düğmeleri kesim pozunu değiştirir. Açı derece cinsindendir.")
        self.rotatehint.pack(anchor="w")
        self.message=ttk.Label(right,text="Kesim planı",font=("Segoe UI",13,"bold"))
        self.message.pack(anchor="w")
        self.mode=ttk.Combobox(right,state="readonly",width=33,
               values=("Küp   /   gerektiğinde çevir","Küp   /   sabit tut","Levhalar   /   parçalı"))
        self.mode.current(0)
        self.mode.pack(fill="x",pady=4)
        self.mode.bind("<<ComboboxSelected>>",self.modechange)
        self.fields={}
        for name,title,val in [
            ("axis","İlk tel doğrultusu","X"),("side","Küp kenarı (mm)","110"),
            ("towers","Kule arası (mm)","600"),("target","Pay hedefi (mm)","0.30"),
            ("kerf","Tam tel kanalı (mm)","0"),("feed","Hız (mm/dk)","60"),
            ("thickness","En kalın levha (mm)","50"),("minimum","En ince levha (mm)","4")]:
            row=ttk.Frame(right)
            row.pack(fill="x",pady=2)
            ttk.Label(row,text=title).pack(side="left")
            if name=="axis":
                entry=ttk.Combobox(row,width=9,state="readonly",values=list("XYZ"))
                entry.set(val)
                entry.bind("<<ComboboxSelected>>",lambda e:self.invalidate())
            else:
                entry=ttk.Entry(row,width=11)
                entry.insert(0,val)
                entry.bind("<KeyRelease>",lambda e:self.invalidate())
            entry.pack(side="right")
            self.fields[name]=entry
        self.parallel=tk.BooleanVar()
        ttk.Checkbutton(right,text="Sadece paralel geçiş",variable=self.parallel,command=self.invalidate).pack(anchor="w",pady=4)
        self.startbtn=tk.Button(right,text="Plan ve G-code oluştur",bg=TEAL,fg="white",relief="flat",
                               font=("Segoe UI",11,"bold"),command=self.start,pady=7)
        self.startbtn.pack(fill="x")
        self.mapbtn=ttk.Button(right,text="3B zımpara renkleri",state="disabled",command=self.colors)
        self.mapbtn.pack(fill="x",pady=4)
        ttk.Label(right,text="Isıtmasız önizleme • Karta gönderilmez.\n0 mm kanal ideal geometridir.",foreground="#9c431a").pack(anchor="w")
        ttk.Button(right,text="G-code klasörünü sına",command=self.dry_run).pack(fill="x",pady=4)
        self.makeguide()
        self.modechange()
        win.after(100,self.tick)

    def close(self):
        if self.busy:
            self.status.config(text="Hesap devam ediyor. Çıktı kaydedilene kadar bekleyin.")
            return
        self.win.destroy()

    def modechange(self,*_):
        for n in ["side","thickness","minimum"]:
            active=(self.mode.current()==2)==(n!="side")
            self.fields[n].config(state="normal" if active else "disabled")
        self.invalidate()

    def invalidate(self):
        self.job=self.meta=None
        self.heat=False
        self.mapbtn.config(state="disabled")
        self.nb.tab(1,state="disabled")
        self.legend.config(text="Kamera   •   Sürükle ve yakınlaştır")
        self.paint()

    def open(self):
        if self.busy:return
        p=filedialog.askopenfilename(parent=self.win,filetypes=[("STL","*.stl")])
        if p:self.load(p)

    def setfield(self,name,v):
        e=self.fields[name]
        if name=="axis":
            e.set(v)
        else:
            e.config(state="normal")
            e.delete(0,"end")
            e.insert(0,str(v))

    def load(self,path):
        try:
            self.raw=load_stl(path)
            self.path=Path(path)
            self.header.config(text=self.path.name[:62]+"    /    "+str(len(self.raw))+" üçgen")
            self.pose("H")
            side=int(math.ceil((max(np.ptp(self.raw,axis=(0,1)))+8)/5)*5)
            self.setfield("side",side)
            self.modechange()
            self.status.config(text="En uzun boy X yönünde yatay. Tel doğrultusunu ve gerçek stok ölçülerini kontrol edin.")
        except Exception as e:
            messagebox.showerror("STL",str(e),parent=self.win)

    def pose(self,axis,s=1):
        if self.raw is None or self.busy:return
        try:
            if axis=="H":self.R=horizontal(self.raw)
            elif axis=="I":self.R=np.eye(3)
            else:
                a=float(self.deg.get().replace(",","."))
                if not 0<a<=360:raise ValueError()
                self.R=rotation(axis,a*s)@self.R
            self.R=np.round(self.R,12)
            self.tri=self.raw@self.R.T
            dims=np.ptp(self.tri,axis=(0,1))
            self.setfield("axis","XYZ"[np.argmax(dims)])
            self.dim.config(text="     ".join(f"{l}  {v:.3f}" for l,v in zip("XYZ",dims))+"  mm")
            self.camera(0,0)
            self.invalidate()
        except ValueError:
            self.status.config(text="Açıyı 0–360° aralığında girin.")

    def colors(self):
        self.heat=not self.heat
        self.legend.config(text="Yeşil  bırak    •    Sarı / turuncu  ölç    •    Kırmızı  hedef üstü    •    Mor  erişilemez" if self.heat else "Model görünümü")
        self.paint()

    def camera(self,yaw,pitch):
        self.yaw,self.pitch,self.zoom=yaw,pitch,1
        self.paint()

    def drag(self,e):
        if self.track:
            x,y=self.track
            self.yaw+=(e.x-x)*.55
            self.pitch+=(e.y-y)*.55
            self.track=e.x,e.y
            self.paint()

    def wheel(self,e):
        self.zoom=min(3.,max(.5,self.zoom*(1.12 if e.delta>0 else .89)))
        self.paint()

    def paint(self):
        if self.raw is None:return
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        if min(w,h)<60:return
        kw={}
        mesh=self.tri
        if self.heat and self.job and "mesh" in self.job:
            mesh=self.job["mesh"]
            kw=dict(amount=self.job["amount"],blocked=self.job["blocked"],target=self.job["cfg"].target)
        im,_=view(mesh,max(64,int(w*self.zoom)),max(64,int(h*self.zoom)),self.yaw,self.pitch,**kw)
        self.photo=ImageTk.PhotoImage(im,master=self.win)
        self.canvas.delete("all")
        self.canvas.create_image(w/2,h/2,image=self.photo)

    def dry_run(self):
        if self.busy:return
        folder=filedialog.askdirectory(parent=self.win,title="Plan.json içeren iş klasörü")
        if not folder:return
        try:
            from replay import run
            report=run(folder)
            errors=", ".join(map(str,report["blocked"])) or "yok"
            new_errors=", ".join(map(str,report["blocked_v1d"])) or "yok"
            msg=(f"{len(report['passes'])} geçiş • {report['targets']} hedef • {report['jogs']} sanal hareket\n"
                 f"En uzun tel {report['max_wire']:.2f} mm\n"
                 f"Gereken ek tel {report['max_wire']-report['gap']:.2f} mm (ısıl değişim hariç)\n"
                 f"Ø0,40 mm tel • V1C göz çakışması   {errors}\n"
                 f"V1D merkezli göz çakışması   {new_errors}\n"
                 f"V1D ideal en az pay {min(report['eye_mm']['V1D']):.3f} mm\n"
                 f"F ile nominal süre {report['motion_s']/60:.1f} dk (parklar arası)\n"
                 "160 darbe/mm varsayımı. Yerel geometri provası. Karta gönderilmedi.")
            messagebox.showinfo("Sanal kart • K01 sınaması",msg,parent=self.win)
        except Exception as exc:
            messagebox.showerror("Sanal kart",str(exc),parent=self.win)

    def start(self,folder=None):
        if self.busy:return
        if self.raw is None:
            self.open()
            if self.raw is None:return
        try:
            vals={k:float(self.fields[k].get().replace(",",".")) for k in self.fields if k!="axis"}
            side=vals.pop("side")
            mode=self.mode.current()
            cfg=Setup(self.fields["axis"].get(),parallel=self.parallel.get(),**vals)
            cfg.validate()
        except ValueError as e:
            self.status.config(text=str(e))
            return
        if not folder:
            folder=filedialog.askdirectory(parent=self.win,title="Yeni planın oluşturulacağı klasör")
            if not folder:return
        self.invalidate()
        self.busy=True
        self.startbtn.configure(state="disabled")
        self.done=set()
        self.pos=0
        self.status.config(text="STL inceleniyor…")
        self.statekey=self.key()
        tri=self.tri
        matrix=self.R.copy()
        title=self.path.stem
        def progress(msg):self.events.put(("progress",msg))
        def work():
            try:
                job=layer_plan(tri,cfg,progress) if mode==2 else block_plan(tri,cfg,side,mode==0,progress)
                path,meta=export_job(job,folder,title,matrix,progress)
                self.events.put(("done",(job,path,meta)))
            except Exception as exc:
                self.events.put(("error",str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def key(self):
        return (self.mode.get(),*[e.get() for e in self.fields.values()],self.parallel.get())

    def tick(self):
        while not self.events.empty():
            kind,val=self.events.get()
            if kind=="progress":
                self.status.config(text=val)
                continue
            self.busy=False
            self.startbtn.config(state="normal")
            if kind=="error":
                self.status.config(text="Plan durdu  •  "+val)
                continue
            self.job,self.folder,self.meta=val
            if self.key()!=self.statekey:
                self.invalidate()
                self.status.config(text="Önceki ayarlarla kaydedildi. Yeni değerler için tekrar plan oluşturun.")
                continue
            self.refresh_steps()
            if not self.meta["layers"]:
                self.mapbtn.config(state="normal")
                self.colors()
        self.win.after(90,self.tick)

    def makeguide(self):
        main=ttk.Frame(self.guide,padding=8)
        main.pack(fill="both",expand=True)
        left=ttk.Frame(main)
        left.pack(side="left",fill="y")
        self.counter=ttk.Label(left,font=("Segoe UI",12,"bold"))
        self.counter.pack(anchor="w",pady=6)
        bar=ttk.Scrollbar(left)
        self.items=tk.Listbox(left,width=34,activestyle="none",exportselection=False,font=("Segoe UI",10),
                              bg="white",fg=INK,selectbackground=TEAL,yscrollcommand=bar.set)
        bar.config(command=self.items.yview)
        bar.pack(side="right",fill="y")
        self.items.pack(fill="both",expand=True)
        self.items.bind("<<ListboxSelect>>",lambda e:self.select(self.items.curselection()[0]) if self.items.curselection() else None)
        right=ttk.Frame(main,padding=(12,0))
        right.pack(fill="both",expand=True)
        self.action=ttk.Label(right,font=("Segoe UI",14,"bold"),foreground=TEAL)
        self.action.pack(anchor="w")
        self.info=ttk.Label(right,wraplength=687,justify="left")
        self.info.pack(anchor="w",pady=7)
        self.route=tk.Canvas(right,width=390,height=220,bg=PAPER,highlightthickness=0)
        self.route.pack(fill="both",expand=True)
        self.route.bind("<Configure>",lambda e:self.show_route())
        self.tip=ttk.Label(right,wraplength=656,justify="left",foreground="#99441d")
        self.tip.pack(anchor="w",pady=5)
        row=ttk.Frame(right)
        row.pack(fill="x",pady=4)
        for k,name in [("map","Zımpara PNG"),("route","Yol PNG"),("html","Rehber"),("dir","Dosyalar")]:
            ttk.Button(row,text=name,command=lambda k=k:self.open_asset(k)).pack(side="left",padx=2)
        row=ttk.Frame(right)
        row.pack(fill="x")
        ttk.Button(row,text="‹ Önceki",command=lambda:self.select(self.pos-1)).pack(side="left")
        self.mark=ttk.Button(row,text="İncelendi • Sonraki",command=self.confirm)
        self.mark.pack(side="left",padx=5)
        ttk.Button(row,text="Sonraki ›",command=lambda:self.select(self.pos+1)).pack(side="left")

    def open_asset(self,k):
        if self.meta is None:return
        if k=="html":f=self.folder/"Operator.html"
        elif k=="dir":f=self.folder
        else:f=self.folder/"Harita"/self.meta["steps"][self.pos][k]
        os.startfile(str(f.resolve()))

    def refresh_steps(self):
        self.nb.tab(1,state="normal")
        self.items.delete(0,"end")
        for i,t in enumerate(self.meta["steps"]):
            self.items.insert("end",("✓ " if i in self.done else "   ")+
                              f"{i+1:02d}   {t['name']}  {t['kind']}")
        self.select(self.pos)
        n=len(self.meta["steps"])
        turns=sum("çevir ve" in x["action"] for x in self.meta["steps"])
        warn="  •  Uyarıları inceleyin" if self.meta["notes"] else ""
        self.status.config(text=f"{n} geçiş  /  {turns} çevirme  /  En yüksek pay {self.meta['peak']:.3f} mm{warn}    •    02 Operatör adımları")

    def select(self,i):
        if not self.meta:return
        n=len(self.meta["steps"])
        self.pos=max(0,min(i,n-1))
        i=self.pos
        self.items.selection_clear(0,"end")
        self.items.selection_set(i)
        self.items.see(i)
        t=self.meta["steps"][i]
        self.action.config(text=f"{i+1:02d}   {t['action']}")
        self.counter.config(text=f"{len(self.done)} / {n} incelendi")
        self.mark.config(text="İşareti kaldır" if i in self.done else "İncelendi • Sonraki")
        a,b=t["station"]
        text=f"{t['pose']}    •    {t['stock']} mm"
        if b>a:text+=f"\nParça aralığı {a:.3f} – {b:.3f} mm"
        self.info.config(text=text+f"\nPark / bitiş    {t['home']}\nKontur    {t['entry']}\n{t['filename']}   veya   {t['single']} (ilk kule)")
        note=" ".join(self.meta["notes"])
        self.tip.config(text=t["tip"]+"  "+note[:223]+"\nIsıtmasız koordinatlar. Ham dosyaları karta göndermeyin.")
        self.show_route()

    def show_route(self):
        if not self.meta:return
        w,h=self.route.winfo_width(),self.route.winfo_height()
        if min(w,h)<40:return
        with Image.open(self.folder/"Harita"/self.meta["steps"][self.pos]["route"]) as im:
            im.thumbnail((w,h))
            self.pic=ImageTk.PhotoImage(im,master=self.win)
        self.route.delete("all")
        self.route.create_image(w/2,h/2,image=self.pic)

    def confirm(self):
        if self.pos in self.done:self.done.remove(self.pos)
        else:
            self.done.add(self.pos)
            self.pos=min(self.pos+1,len(self.meta["steps"])-1)
        (self.folder/"Incelenen.txt").write_text("\n".join(str(i+1) for i in sorted(self.done)))
        self.refresh_steps()


def launch(parent):
    win=tk.Toplevel(parent)
    win.transient(parent)
    app=Cam(win)
    win.grab_set()
    return app


if __name__=="__main__":
    import sys
    root=tk.Tk()
    root.tk.call("tk","scaling",1.32)
    ttk.Style().theme_use("clam")
    app=Cam(root)
    if len(sys.argv)>1:
        app.load(sys.argv[1])
    if len(sys.argv)>2 and app.raw is not None:
        app.start(sys.argv[2])
    root.mainloop()
