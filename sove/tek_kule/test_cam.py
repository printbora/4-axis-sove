import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from importlib.util import find_spec
import math

@unittest.skipUnless(all(find_spec(k) for k in ("shapely","PIL","numpy")),"CAM optional")
class CamTest(unittest.TestCase):
    def setUp(self):
        from demo import model,write_stl
        from geometry import load_stl
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.p=Path(folder.name)
        self.stl=write_stl(self.p/"demo.stl",model(0,0,2))
        self.t=load_stl(self.stl)

    def test_ascii_and_open(self):
        from geometry import load_stl
        import numpy as np
        f=self.p/"test.stl"
        f.write_text("solid s\n"+"".join("vertex %f %f %f\n"%tuple(x) for x in self.t.reshape(-1,3))+"endsolid\n")
        self.assertTrue(np.allclose(load_stl(f),self.t))
        from demo import write_stl
        with self.assertRaises(ValueError):load_stl(write_stl(self.stl,self.t[:-1]))

    def test_slices(self):
        from demo import model
        from geometry import Setup,Model
        generated=Model(model(0,8),Setup()).plan()
        self.assertEqual(len(generated),3)
        self.assertLess(max(x.excess for x in generated),.01)
        curve=Model(model(),Setup()).plan()
        self.assertGreater(len(curve),3)
        self.assertLessEqual(max(x.excess for x in curve),.30)
        self.assertAlmostEqual(sum(x.size for x in curve),120)

    def test_cube(self):
        from geometry import Setup
        from stock import block_plan,within
        with self.assertRaises(ValueError):block_plan(self.t,Setup(),30,True)
        result=block_plan(self.t,Setup(parallel=True),130,True)
        self.assertGreaterEqual(len(result["tasks"]),2)
        for t in result["tasks"]:
            self.assertTrue(within(t.code))
            self.assertTrue((t.code[0]==t.code[-1]).all())
            self.assertTrue((t.code[1]==t.code[-2]).all())
        self.assertTrue(all(b<=a for a,b in zip(result["stats"],result["stats"][1:])))

    def test_round_trip(self):
        from geometry import Setup
        from stock import layer_plan
        from workshop import export_job
        import numpy as np
        from replay import run,parse
        job=layer_plan(self.t,Setup(thickness=120))
        base,meta=export_job(job,self.p,"CAM",np.eye(3))
        rep=run(base)
        self.assertEqual(len(rep["passes"]),1)
        self.assertLess(rep["peak_error"],.0045)
        self.assertTrue((base/"Harita/P01.png").is_file())
        f=base/"01_XZUW/001_XZUW.nc"
        text=f.read_text()
        for alt in (text.replace("M5","M3 S90"),text.replace("G21","G20"),text+"G1 X0\n"):
            f.write_text(alt)
            with self.assertRaises(ValueError):parse(f,True)

    def test_v1d_park_and_feed(self):
        import numpy as np
        from geometry import Setup,TRAVEL
        from stock import block_plan
        from workshop import export_job
        from replay import run,eye_margin
        job=block_plan(self.t,Setup(kerf=.4),130,True)
        for task in job["tasks"]:
            self.assertTrue(np.all(task.code>=10))
            self.assertTrue(np.all(task.code<=np.tile(TRAVEL-10,2)))
            self.assertGreater(math.dist(task.code[0,:2],TRAVEL/2),math.sqrt(3)*65+2.99)
        self.assertLess(eye_margin(.52,"V1C"),0)
        self.assertGreater(eye_margin(.52,"V1D"),.59)
        base,_=export_job(job,self.p,"Test",np.eye(3))
        report=run(base)
        self.assertFalse(report["blocked_v1d"])
        self.assertGreater(report["motion_s"],0)
        for sub,name in (("01_XZUW","001_XZUW.nc"),("02_XZ_prova","001_XZ.nc")):
            f=base/sub/name
            old=f.read_text()
            f.write_text(old.replace("F60.000","F59.000",1))
            with self.assertRaisesRegex(ValueError,"F değeri"):run(base)
            f.write_text(old)

        f=base/"01_XZUW/001_XZUW.nc"
        f.write_text(f.read_text().replace("gap 600.000","gap 750.000"))
        with self.assertRaisesRegex(ValueError,"kule aralığı"):run(base)

    def test_pose_and_controls(self):
        import cam
        import numpy as np
        r=cam.tk.Tk()
        r.withdraw()
        a=cam.Cam(r)
        a.load(self.stl)
        a.pose("Y")
        self.assertAlmostEqual(np.linalg.det(a.R),1.)
        a.pose("H")
        self.assertEqual(np.ptp(a.tri,axis=(0,1)).argmax(),0)
        before=a.R.copy()
        a.camera(45,30)
        self.assertTrue(np.allclose(before,a.R))
        a.close()

if __name__=="__main__":unittest.main()
