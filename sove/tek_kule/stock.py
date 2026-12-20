"""Indexed blank and oblique wire sweeps. Geometry only, never sends serial data."""
from dataclasses import dataclass
import math
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, LineString
from geometry import TRAVEL, AXES, require, within, project, loops

CENTER = TRAVEL/2
CLEAR = 3.
RESERVE = 10.  # V1D dry-run allowance at each physical travel limit, mm
ROUNDING = .040  # Includes quantization, contour simplification and skew projection
# Rows are horizontal (+left), vertical (+up), depth (+towards tower 2).
BASE = np.array([[1.,0,0],[0,0,1],[0,1,0]])
ROT = [np.eye(3), np.array([[0,0,-1],[0,1,0],[1,0,0]]),
       np.array([[1,0,0],[0,0,-1],[0,1,0]])]


def labels(matrix):
    return tuple(("+" if row[i] > 0 else "-")+"XYZ"[i]
                 for row in matrix for i in [np.argmax(abs(row))])


def frame_order(axis):
    order = {"Y":[0,1,2],"X":[1,0,2],"Z":[2,0,1]}[axis]
    return [ROT[i]@BASE for i in order]


@dataclass
class Pass:
    group: str
    orientation: tuple
    kind: str
    shape: np.ndarray
    code: np.ndarray
    tip: str
    stock: tuple
    start: float = 0.
    end: float = 0.
    index: int = 0
    file: str = ""


def cut_path(wire, span, width, blank, margin=3.):
    """Exterior support line at the rightmost point of both profiles.
    From park to lead all interpolated stock stations stay outside the blank.
    Approach and departure share a kerf. Both ends are at rest outside after exit.
    """
    contour = project(wire, width, span, CENTER)
    require(within(contour), "Kontur 500 × 240 mm hareketi aşıyor.")
    face_entry = wire[:,0,:].copy()
    face_entry[:,0] = -blank[0]/2-margin
    # Constant X outside the right face before entry. Z follows the start vertex.
    lead = project(face_entry[:,None,:],width,span,CENTER)[0]
    park = np.tile(CENTER-np.array(blank[:2])/2-margin,2)
    code = np.vstack((park, lead, contour, lead, park))
    require(within(code), "Giriş için makine boşluğu yok.")
    return code


def cloud_from_mesh(tri):
    # Verify consistent winding before using face normals for sanding distances.
    flat = np.round(tri.reshape(-1,3),6)
    _, ids = np.unique(flat, axis=0, return_inverse=True)
    ids = ids.reshape(-1,3).astype(np.int64)
    a,b = ids.ravel(),np.roll(ids,1,axis=1).ravel()
    require(len(np.unique(a*(ids.max()+1)+b)) == len(a),
            "Yüz yönleri tutarsız. STL normallerini dışa doğru yeniden hesaplayın.")
    vol = np.einsum("ij,ij->i",tri[:,0],np.cross(tri[:,1],tri[:,2])).sum()
    require(abs(vol)>1e-8, "STL hacmi okunamadı.")
    # Subdivide long faces by longest edge. Limit the density of the colour map.
    work = tri
    while len(work) < 42000:
        length = np.linalg.norm(work-np.roll(work,-1,axis=1),axis=2)
        ids = np.flatnonzero(length.max(1)>4.)
        if len(ids)==0:break
        if len(ids)>42000-len(work):
            ids = ids[np.argsort(-length[ids].max(1))[:42000-len(work)]]
        j = length[ids].argmax(1)
        a,b,c = [work[ids,(j+k)%3] for k in range(3)]
        mid = (a+b)/2
        work = np.concatenate([np.delete(work,ids,axis=0),
                               np.stack([a,mid,c],axis=1),np.stack([mid,b,c],axis=1)])
    normals = np.cross(work[:,1]-work[:,0],work[:,2]-work[:,0])*np.sign(vol)
    areas = np.linalg.norm(normals,axis=1)
    require(areas.min()>1e-12,"Sıfır alanlı üçgen var.")
    return work,work.mean(axis=1),normals/areas[:,None],areas/2


def silhouette(tri, slope):
    """Projected union of all faces. Only the outer skin is reachable from outside."""
    planes = tri[:,:,:2] - tri[:,:,2:]*slope
    a,b = planes[:,1]-planes[:,0],planes[:,2]-planes[:,0]
    planes = planes[abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])>1e-10]
    geom = sh.union_all(sh.polygons(planes),grid_size=.00001)
    require(geom.geom_type=="Polygon" and geom.is_valid,
            "İzdüşüm tek bir dış kontur değil. Gövdeleri ayrı planlayın.")
    return Polygon(geom.exterior),sum(Polygon(r).area>.01 for r in geom.interiors)


def ray_remaining(xy,dirs,poly,old):
    """Distance from target along the outward normal to the first swept boundary."""
    speed = np.linalg.norm(dirs,axis=1)
    active = (speed>1e-8)&(old>.00001)
    pts = xy[active]
    result = old.copy()
    if len(pts):
        rim = poly.boundary
        # A target must remain inside every sweep. Do not label a gouge as surplus.
        near = sh.distance(sh.points(pts),rim)
        require(not np.any((near>.002) & ~sh.contains_xy(poly,pts[:,0],pts[:,1])),
                "Telafiden sonra modelde malzeme kaybı görünüyor.")
        check = (near<speed[active]*old[active]+.00001)
        idx = np.flatnonzero(active)[check]
        if len(idx):
            start = xy[idx]
            end = start+dirs[idx]*(old[idx,None]+.0001)
            rays = sh.linestrings(np.stack([start,end],axis=1))
            crossing = sh.intersection(rays,rim)
            travel = sh.distance(sh.points(start),crossing)/speed[idx]
            result[idx] = np.fmin(old[idx],travel)
            result[idx[near[check]<.00002]] = 0.
    return result


def make_sweep(oriented, local, norm, slope, cfg, blank, matrix, prev):
    hull,holes = silhouette(oriented,slope)
    # A cylindrical kerf projects as an ellipse. Work in the perpendicular metric.
    sl = np.linalg.norm(slope)
    stretch = np.eye(2) if sl==0 else np.eye(2)+np.outer(slope,slope)/(1+np.sqrt(1+sl*sl))
    inv = np.linalg.inv(stretch)
    h = Polygon(np.asarray(hull.exterior.coords)@inv)
    # A small geometric guard covers projection rounding and contour simplification.
    path = h.buffer(cfg.kerf/2+ROUNDING,join_style="mitre").simplify(.002)
    require(path.geom_type=="Polygon" and len(path.interiors)==0, "İzdüşümde erişilemeyen kontur var.")
    cut = path.buffer(-cfg.kerf/2,quad_segs=16) if cfg.kerf else path
    require(cut.geom_type=="Polygon" and cut.buffer(.0005).covers(h),
            "Kesim genişliği bu açıda şekli bozuyor.")
    cut = Polygon(np.asarray(cut.exterior.coords)@stretch)
    ring = np.asarray(path.exterior.coords)[:-1]@stretch
    ring = np.roll(ring,-ring[:,0].argmin(),axis=0)
    ring = np.vstack([ring,ring[0]])
    wire = np.stack([ring-slope*blank[2]/2,ring+slope*blank[2]/2])
    require(wire[:,:,0].min()>-blank[0]/2-CLEAR and wire[:,:,1].min()>-blank[1]/2-CLEAR
            or np.any(slope), "Başlangıç için daha geniş bir boşluk gerekli.")
    # For an inclined wire the lead must start past the whole skew projection.
    margin = CLEAR + abs(slope[0])*blank[2]/2
    # Keeping equal X at lead could sweep through the protected shape as tilt changes.
    # Keep the inclination fixed throughout approach, cut and return.
    contour = project(wire,blank[2],cfg.towers,CENTER)
    lead = contour[0].copy()
    edge = min(-blank[0]/2-margin, ring[0,0]-CLEAR)
    lead[[0,2]] = CENTER[0]+edge+np.array([-1,1])*cfg.towers*slope[0]/2
    # During re-indexing even a corner of the centred cube must clear the wire.
    park_offset = blank[:2]/2+CLEAR
    turn = np.linalg.norm(blank)/2+CLEAR
    park_offset[0] = max(park_offset[0], math.sqrt(max(0.,turn**2-park_offset[1]**2)))
    park = np.tile(np.floor((CENTER-park_offset)*40)/40,2)
    code = np.vstack([park,lead,contour,lead,park])
    require(within(code) and np.all(code>=RESERVE) and np.all(code<=np.tile(TRAVEL-RESERVE,2)),
            "Küp geçişinde eksen uçlarında 10 mm prova payı kalmıyor.")
    # Prove the entry line in projected coordinates never enters the protected polygon.
    approach = LineString([(edge,ring[0,1]),tuple(ring[0])])
    require(approach.distance(hull) >= cfg.kerf/2-.0001, "Giriş, korunacak yüzeye fazla yakın.")
    require(approach.disjoint(hull), "Girişte modele temas var.")
    xy = local[:,:2]-local[:,2:]*slope
    dirs = norm[:,:2]-norm[:,2:]*slope
    residual = ray_remaining(xy,dirs,cut,prev)
    degrees = np.degrees(np.arctan(slope))
    angle = "Düz" if sl==0 else f"Eğim X {degrees[0]:+.2f}° / Z {degrees[1]:+.2f}°"
    task = Pass("",labels(matrix),angle,wire,code,
                "Sağ dış kenardan girin. Aynı izi geri izleyip park konumuna çıkın.",tuple(blank))
    return task,residual,holes

def slopes(norm,areas,blank,cfg):
    yield np.zeros(2)
    if cfg.parallel:return
    # Choose slopes parallel to high-area target faces. Limit both tower excursions.
    cap = np.maximum(0,(TRAVEL-blank[:2]-2*(CLEAR+RESERVE+.05))/(cfg.towers+blank[2]))
    # The V1D review only covers moderate tilt. Keep rods clear even at shorter spans.
    cap = np.minimum(cap, [0.52, 0.175])
    scores = {}
    for axis in (0,1):
        ok = abs(norm[:,axis])>1e-5
        vals = np.clip(-norm[ok,2]/norm[ok,axis],-cap[axis],cap[axis])
        for value,weight in zip(vals,areas[ok]*np.abs(norm[ok,axis])):
            if abs(value)<.0001:continue
            key = (axis,round(float(value),5))
            scores[key]=scores.get(key,0)+weight
    for axis,value in sorted(scores,key=scores.get,reverse=True)[:6]:
        slope = np.zeros(2)
        slope[axis] = value
        yield slope


def obstruction(points, normals, tri, stock_amount):
    """Mask recesses where a normal segment meets the target again before reaching air."""
    blocked = np.zeros(len(points),bool)
    tree = sh.STRtree(sh.box(*tri[:,:,:2].min(axis=1).T,*tri[:,:,:2].max(axis=1).T))
    # Bound temporary allocations for fine meshes.
    infer = np.flatnonzero(stock_amount>.005)
    for k in range(0,len(infer),96):
        rows = infer[k:k+96]
        s = points[rows]
        e = s + normals[rows]*stock_amount[rows,None]
        ids, f = tree.query(sh.box(*np.minimum(s,e)[:,:2].T,*np.maximum(s,e)[:,:2].T))
        i = rows[ids]
        lo = np.minimum(points[i,2],e[ids,2])
        hi = np.maximum(points[i,2],e[ids,2])
        ok = (tri[f,:,2].min(axis=1)<=hi)&(tri[f,:,2].max(axis=1)>=lo)
        i,f = i[ok],f[ok]
        a = tri[f,0]
        ab,ac = tri[f,1]-a,tri[f,2]-a
        def dot(x,y): return np.einsum("ij,ij->i",x,y)
        p = np.cross(normals[i],ac)
        det = dot(ab,p)
        inv = np.divide(1.,det,out=np.zeros_like(det),where=abs(det)>1e-11)
        v0 = points[i]-a
        q = np.cross(v0,ab)
        u,v,t = dot(v0,p)*inv,dot(normals[i],q)*inv,dot(ac,q)*inv
        hit = (u>=-1e-7)&(v>=-1e-7)&(u+v<1.0000001)&(t>.0001)&(t<stock_amount[i]-.0001)
        blocked[i[hit]] = True
    return blocked


def bore_mask(tri, points):
    """Group samples by axial station. Internal shoulders are not sanding allowances."""
    from geometry import Model,Setup
    axis="XYZ"[np.argmax(np.ptp(tri,axis=(0,1)))]
    try:
        model=Model(tri,Setup(axis=axis))
    except ValueError:
        return np.zeros(len(points),bool)
    local=points[:,model.axes]-model.low
    length=model.size[2]
    pitch=max(.10,length/400)
    edge=np.r_[0,model.d0[model.d0==model.d1],length]
    groups=np.round(local[:,2]/pitch)*pitch
    for d in np.unique(edge):
        groups[abs(local[:,2]-d)<.0001]=d
    mask=np.zeros(len(points),bool)
    for d in np.unique(groups):
        ix=np.flatnonzero(groups==d)
        xy=sh.points(local[ix,:2])
        for side in (-.0002,.0002):
            station=d+side
            if not 0<station<length:continue
            try:
                region=model.section(station)
            except (ValueError,sh.errors.GEOSException):
                continue
            for part in sh.get_parts(region):
                if len(part.interiors)==0:continue
                outer=sh.distance(xy,part.exterior)
                for ring in part.interiors:
                    inside=sh.contains(Polygon(ring),xy)
                    nearer=sh.distance(xy,ring)<outer
                    mask[ix[inside | nearer]] = True
    return mask


def block_plan(tri,cfg,side,turns,progress=lambda s:None):
    cfg.validate()
    lo,hi = tri.min(axis=(0,1)),tri.max(axis=(0,1))
    center = (lo+hi)/2
    tri = tri-center
    require(np.isfinite(side) and side+1e-7>=max(hi-lo),
            f"Küp küçük. En az {max(hi-lo):.2f} mm gerekli. İşleme payı ekleyin.")
    require(side<cfg.towers and side+2*CLEAR<=TRAVEL.min(),
            "Küp, kule aralığına ve 240 mm yüksekliğe park payıyla sığmalı.")
    require(len(tri)<=100000,"Sabit küp planı için ağı 100.000 üçgenin altına indirin.")
    mesh,pts,norm,w = cloud_from_mesh(tri)
    # Uncut cube, centred at machine X250 Z120, centred between the towers.
    prev = np.min((side/2-np.sign(norm)*pts)/np.maximum(abs(norm),1e-14),axis=1)
    prev = np.maximum(0,prev)
    tasks,stats,notes = [],[],[]
    for turn,matrix in enumerate(frame_order(cfg.axis)):
        if turn and (not turns or prev.max()<=cfg.target):break
        blank = np.full(3,side)
        oriented,local,normal = tri@matrix.T,pts@matrix.T,norm@matrix.T
        for j,slope in enumerate(slopes(normal,w,blank,cfg)):
            progress(f"Tel yönü {labels(matrix)[2]}   •   Açı {j+1}   •   {len(tasks)} geçiş seçildi")
            try:
                op,res,holes = make_sweep(oriented,local,normal,slope,cfg,blank,matrix,prev)
            except (ValueError,sh.errors.GEOSException) as exc:
                notes.append(f"{labels(matrix)[2]} / {j+1} • {exc}")
                continue
            # Add a pass only if it reduces work still above tolerance.
            improvement = np.minimum(prev-res,np.maximum(0,prev-cfg.target))
            if tasks and improvement.max()<.005:continue
            op.group = "Tel " + op.orientation[2]
            op.index = len(tasks)+1
            tasks.append(op)
            prev = res
            stats.append(float(prev.max()))
            if holes:notes.append(f"{op.group} • {holes} kapalı boşluk dıştan erişilemedi.")
            if prev.max()<=cfg.target:break
    require(tasks, "Uygun geçiş yok. "+" ".join(notes[:2]))
    progress("İç boşluklar ve yüzey erişimi kontrol ediliyor")
    blocked = obstruction(pts, norm, tri, prev) | bore_mask(tri,pts)
    if blocked.any():
        notes.append("Mor yüzeylerde model tekrar kesişiyor. Zımparalamayın. Ayrı iç işlem gerekir.")
    return dict(tasks=tasks,stats=stats,notes=list(dict.fromkeys(notes)),blocked=blocked,
                mesh=mesh+center,raw=tri+center,normals=norm,amount=prev,
                center=center,blank=side,parts=[],cfg=cfg)


def layer_plan(tri,cfg,progress=lambda s:None):
    from geometry import Model
    m = Model(tri,cfg)
    parts = m.plan(progress)
    steps,stats,notes = [],[],[]
    orientation = tuple("+"+"XYZ"[i] for i in m.axes)
    for i,p in enumerate(parts,1):
        group = f"P{i:02d}"
        stock = np.r_[m.size[:2]+8,p.size]
        for j,(hole,wire) in enumerate(p.paths,1):
            wire = wire-m.size[:2]/2
            # A shared right-hand approach is valid for one outside ring.
            # Multiple islands or bores require a separate threading operation.
            if hole or sum(not h for h,_ in p.paths)>1:
                code = project(wire,p.size,cfg.towers,m.origin+m.size[:2]/2)
                tip = "Ayrı başlangıç gerekir. Teli ilk noktada önceden hazırlayın. İçten dışa geçiş yok."
            else:
                code = cut_path(wire,cfg.towers,p.size,stock)
                tip = "Sağ dış kenardan girin ve aynı izden çıkın."
            require(within(code), "Giriş ya da çıkış hareket alanını aşıyor.")
            op = Pass(group,orientation,("İç" if hole else "Dış")+" • "+p.method,
                      wire,code,tip,tuple(stock),p.start,p.end,len(steps)+1)
            steps.append(op)
            stats.append(p.excess)
        if p.missing>.005:
            notes.append(f"{group} • {p.missing:.3f} mm malzeme kaybı. Zımparayla düzeltilemez.")
    if m.repaired:
        notes.append(f"İç kesitlerde küçük kesişim düzeltmesi • {min(m.repaired):.3f}–{max(m.repaired):.3f} mm. Kaynak STL korunuyor.")
    return dict(tasks=steps,stats=stats,notes=notes,parts=parts,cfg=cfg,
                center=(tri.min(axis=(0,1))+tri.max(axis=(0,1)))/2,raw=tri)
