import math
import re
import threading
import unittest
from unittest.mock import patch
from corexy import Drive, Link, PATHS, board, segments, status, bounds

INFO="[VER:1.2i.test:]\n[AXS:4:XZUW]\n[OPT:VNMGZH,15,128]"
CFG="$1=255\n$3=11\n$5=0\n$13=0\n$20=0\n$21=0\n$22=0\n$100=160.000\n$101=400.000"
GC="[GC:G0 G54 G17 G21 G90 G94 M5 M9 T0 F0 S0]"

class Card:
    def __init__(self):
        self.sent=[]
        self.buf=[]
        self.pos=[0.,0.,0.,0.]
        self.pins=""
        self.trip=False
        self.busy=False
        self.slip=False
    def write(self,raw):
        s=raw.decode("ascii").strip()
        self.sent.append(s)
        if s=="?":
            state="Jog" if self.busy else "Idle"
            coords=",".join(f"{a:.3f}" for a in self.pos)
            self.buf.append(f"<{state}|MPos:{coords}|FS:0,0|Pn:{self.pins}>")
            self.busy=False
            return
        if s.startswith("$J="):
            self.busy=True
            if self.trip:self.pins="Z"
            for i,(letter,scale) in enumerate(zip("XZ",(160,400))):
                move=float(re.search(letter+r"([-.\d]+)",s)[1])
                self.pos[i]=round((self.pos[i]+move)*scale)/scale
            if self.slip:self.pos[2]=1
        elif s!="M5":
            self.buf.extend({"$I":INFO,"$$":CFG,"$G":GC}[s].splitlines())
        self.buf.append("ok")
    def readline(self):
        return (self.buf.pop(0)+"\r\n").encode()

class Test(unittest.TestCase):
    def setUp(self):
        self.c=Card()
        self.stop=threading.Event()
        self.l=Link(self.c,lambda x:None,self.stop)
        self.l.setup()
        self.d=Drive(160,400,160)
    def test_axes(self):
        self.assertEqual(self.d.motors(1,0),(160,160))
        self.assertEqual(self.d.motors(0,1),(160,-160))
        self.assertEqual(self.d.motors(1,1),(320,0))
        self.assertEqual(self.d.motors(1,-1),(0,320))
        self.assertEqual(self.d.jog(1,0)[1],(1,.4))
        self.assertEqual(Drive(160,400,80,True,False,True).motors(0,1),(80,80))
    def test_guards(self):
        for s in ("M3 S0","M3 S100","G1 U1","$H","$X","$100=1","$J=G91 X2\nM3"):
            with self.assertRaises(ValueError):self.l.request(s)
        for text in (INFO.replace("VN","VCN"),INFO.replace("XZUW","XYZ"),""):
            with self.assertRaises(ValueError):board(text,CFG,GC)
        with self.assertRaises(ValueError):board(INFO,CFG,GC.replace("M5","M3"))
        for a in ("$20=0","$22=0","$1=255","$13=0","$101=400.000"):
            with self.assertRaises(ValueError):board(INFO,CFG.replace(a,""),GC)
    def test_bounds(self):
        bounds(500,240,True)
        for p in ((-1,0),(500,241),(501,0),(0,-1)):
            with self.assertRaises(ValueError):bounds(*p,True)
        with self.assertRaises(ValueError):bounds(31,0,False)
        with self.assertRaises(ValueError):self.d.jog(3,0)
    def test_status(self):
        self.assertEqual(status("<Idle|WPos:0,0,0,0|Pn:XZ|FS:0,0>")[1],set("XZ"))
        for s in ("Alarm","<Hold|MPos:0,0,0,0|FS:0,0>","<Idle|MPos:0,0,0,0|FS:0,20>",
                  "<Idle|MPos:0,0,0,0|FS:0,0|Pn:U>","<Idle|MPos:0,0,nan,0|FS:0,0>"):
            with self.assertRaises(ValueError):status(s)
    @patch("corexy.time.sleep")
    def test_paths(self,_):
        for k in (40,80,160,320):
            for target in PATHS.values():
                d=Drive(160,400,k)
                x=z=0
                for i,j in segments(target,k):
                    x+=i;z+=j
                    self.assertLessEqual(math.hypot(i,j),2)
                    self.l.move(d,i,j)
                    a,b,u,w=self.c.pos
                    self.assertEqual((u,w),(0,0))
                    self.assertAlmostEqual((160*a+400*b)/(2*k),x)
                    self.assertAlmostEqual((160*a-400*b)/(2*k),z)
                self.assertEqual(self.c.pos,[0.,0.,0.,0.])
        for s in self.c.sent:
            if s.startswith("$J="):
                self.assertNotRegex(s,r"[UWMS]")
    def test_export(self):
        from corexy import logical_gcode
        for targets in PATHS.values():
            lines=logical_gcode(targets).splitlines()
            self.assertEqual(lines[2:4],["G21 G90 G94","M5"])
            self.assertEqual(lines[4],lines[-2])
            for l in lines[4:-1]:
                self.assertRegex(l,r"^G1 X[0-9.]+ Z[0-9.]+ F60$")
            self.assertEqual(len(lines),len(targets)+6)

    def test_stop(self):
        self.stop.set()
        with self.assertRaises(ValueError):self.l.move(self.d,1,0)
        self.assertFalse(any(s.startswith("$J") for s in self.c.sent))
    def test_trip(self):
        self.c.trip=True
        with self.assertRaisesRegex(ValueError,"Limit"):self.l.move(self.d,1,0)
    def test_block_limit(self):
        self.c.pins="X"
        with self.assertRaisesRegex(ValueError,"Limit"):self.l.move(self.d,-1,0)
        self.l.move(self.d,.25,0)
    def test_wrong_tower(self):
        self.c.slip=True
        with self.assertRaisesRegex(ValueError,"konumu"):self.l.move(self.d,.25,0)
    def test_disconnect(self):
        with patch.object(self.c,"readline",side_effect=OSError):
            with self.assertRaises(OSError):self.l.move(self.d,.25,0)
    def test_gui_offline(self):
        import panel
        with patch.object(panel.serial,"Serial",side_effect=AssertionError),patch.object(panel,"comports",return_value=[]):
            r=panel.tk.Tk()
            r.withdraw()
            ui=panel.Panel(r)
            ui.jog(1,0)
            r.after(300,r.quit)
            r.mainloop()
            self.assertEqual((ui.x,ui.z),(.25,0))
            self.assertFalse(ui.busy)
            ui.close()

if __name__=="__main__":
    unittest.main()
