"""Wire CAM. Coordinates are (profile X, profile Z, stack station), in mm."""
import re
import math
import struct
from pathlib import Path
from dataclasses import dataclass
from functools import lru_cache
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, LineString

AXES = {"Y": (0, 2, 1), "X": (1, 2, 0), "Z": (0, 1, 2)}
TRAVEL = np.array([500., 240.])
MAX_PARTS = 96


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


@dataclass(frozen=True)
class Setup:
    axis: str = "Y"
    thickness: float = 50.
    minimum: float = 4.
    target: float = .30
    towers: float = 600.
    kerf: float = 0.
    feed: float = 60.
    parallel: bool = False

    def validate(self):
        require(self.axis in AXES, "Kesit eksenini seçin.")
        require(0.5 <= self.minimum <= self.thickness < self.towers <= 5000,
                "En ince parça en az 0,5 mm olmalı. En kalın parça kule aralığından küçük olmalı.")
        require(.05 <= self.target <= 5 and 0 <= self.kerf <= 5,
                "Hedef 0,05–5 mm, telin tam kesim genişliği 0–5 mm olmalı.")
        require(1 <= self.feed <= 600, "Önizleme hızı 1–600 mm/dk olmalı.")


def load_stl(path):
    path = Path(path)
    require(0 < path.stat().st_size <= 100_000_000, "Boş dosya veya 100 MB sınırı aşıldı.")
    raw = path.read_bytes()
    if len(raw) >= 84 and len(raw) == 84 + 50 * struct.unpack_from("<I", raw, 80)[0]:
        dtype = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        tri = np.frombuffer(raw, offset=84, dtype=dtype)["v"].astype(float)
    else:
        lines = re.findall(rb"(?im)^[ \t]*vertex[ \t]+([^\r\n]+)", raw)
        require(len(lines) and len(lines) % 3 == 0, "Geçerli ASCII veya ikili STL seçin.")
        tri = np.array([line.split() for line in lines], dtype=float).reshape(-1, 3, 3)
    require(4 <= len(tri) <= 600_000, "STL 4–600.000 üçgen içermeli.")
    require(np.isfinite(tri).all(), "STL koordinatları geçersiz.")
    # Use common vertex indices to catch open edges and non-manifold meshes.
    _, idx = np.unique(np.round(tri.reshape(-1, 3), 6), axis=0, return_inverse=True)
    idx = idx.reshape(-1, 3).astype(np.int64)
    nxt = np.roll(idx, 1, axis=1)
    require(not np.any(idx == nxt), "Sıfır uzunluklu kenar var. Ağı onarın.")
    key = np.minimum(idx, nxt)*(idx.max()+1) + np.maximum(idx, nxt)
    _, counts = np.unique(key, return_counts=True)
    require(np.all(counts == 2), "STL kapalı değil veya çoklu kenar var. Ağı onarın.")
    return tri


def faces(area):
    return sorted(sh.get_parts(area), key=lambda p: (p.centroid.x, p.centroid.y))


def loops(area):
    result = []
    for p in faces(sh.orient_polygons(area)):
        for r in [*sorted(p.interiors, key=lambda h: (h.centroid.x, h.centroid.y)), p.exterior]:
            a = np.asarray(r.coords)[:-1]
            # Start on the exposed edge, with a deterministic tie at the lower corner.
            i = np.argmin(np.where(a[:, 0] <= a[:, 0].min()+1e-5, a[:, 1], np.inf))
            result.append((not r.is_ccw, np.roll(a, -i, axis=0)))
    return result


def signature(area):
    return tuple(len(p.interiors) for p in faces(area))


def pair(a, b):
    # Equal arc-length phase. Preserve every original corner on both faces.
    def arc(p):
        q = np.vstack((p, p[0]))
        t = np.r_[0., np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
        return t/t[-1], q
    u, p = arc(a)
    v, q = arc(b)
    # Match corresponding CAD vertices and hard corners before interpolating.
    def turns(p):
        e = np.roll(p, -1, axis=0)-p
        e = e/np.linalg.norm(e, axis=1)[:,None]
        return np.flatnonzero(np.sum(e*np.roll(e, 1, axis=0),axis=1) < .84)
    ca, cb = turns(a), turns(b)
    if len(a) == len(b) and np.max(abs(u-v)) < .025 and np.array_equal(ca, cb):
        return np.stack([p,q])
    ca = np.unique(np.r_[0, ca, len(a)])
    cb = np.unique(np.r_[0, cb, len(b)])
    if len(ca) == len(cb) and np.max(abs(u[ca]-v[cb])) < .08:
        v = np.interp(v, v[cb], u[ca])
    w = np.unique(np.r_[u, v])
    w = w[np.r_[np.diff(w) > 1e-9, True]]
    return np.stack([np.column_stack([np.interp(w, t, xy[:, j]) for j in (0, 1)])
                     for t, xy in ((u, p), (v, q))])


def area_of(paths, t):
    polys, holes = [], []
    for hole, wire in paths:
        p = (1-t)*wire[0] + t*wire[1]
        if hole:
            holes.append(p)
        else:
            polys.append(Polygon(p, holes))
            holes = []
    poly = sh.MultiPolygon(polys)
    if poly.is_empty or not poly.is_valid or holes:
        raise ValueError("Ara kesitte konturlar çakışıyor.")
    return poly


def samples(ring, spacing=1.):
    ends = np.roll(ring, -1, axis=0)
    steps = np.maximum(1, np.ceil(np.linalg.norm(ends-ring, axis=1)/spacing).astype(int))
    idx = np.repeat(np.arange(len(ring)), steps)
    ratio = (np.arange(len(idx)) - np.repeat(np.cumsum(steps)-steps, steps))/steps[idx]
    return ring[idx] + ratio[:, None]*(ends-ring)[idx]


def signed(points, area):
    dist = sh.distance(sh.points(points), area.boundary)
    return np.where(sh.contains_xy(area, points[:, 0], points[:, 1]), -dist, dist)


@dataclass
class Piece:
    start: float
    end: float
    method: str
    paths: list
    stations: list
    excess: float
    missing: float
    residual: list

    @property
    def size(self):
        return self.end-self.start


def project(wire, depth, span, origin):
    # Blank centred between towers. Its near face is at (span-depth)/2.
    middle = wire.mean(axis=0) + origin
    delta = (wire[1]-wire[0]) * (span/(2*depth))
    return np.hstack([middle-delta, middle+delta])


def within(p):
    return p.min() >= -1e-6 and np.all(p <= np.tile(TRAVEL, 2)+1e-6)


class Model:
    def __init__(self, tri, setup):
        setup.validate()
        self.cfg = setup
        self.axes = AXES[setup.axis]
        raw = tri[:, :, self.axes]
        self.low = raw.min(axis=(0, 1))
        self.tri = raw-self.low
        self.size = self.tri.max(axis=(0, 1))
        require(np.all(self.size > .001), "STL hacmi sıfır.")
        self.origin = (TRAVEL-self.size[:2])/2
        require(np.all(self.origin >= 7), "500 × 240 mm hareket ve kenar payı aşıldı. Ekseni değiştirin.")
        self.d0 = self.tri[:, :, 2].min(axis=1)
        self.d1 = self.tri[:, :, 2].max(axis=1)
        self.levels = np.unique(self.tri[:, :, 2])
        self.section = lru_cache(maxsize=150)(self._section)
        self.repaired = []

    def _section(self, d):
        # Avoid cutting exactly through an STL vertex.
        if np.any(abs(self.levels-d) < 1e-8):
            d += 2e-6
        f = self.tri[(self.d0 < d) & (d < self.d1)]
        require(len(f) > 0, f"{d:.3f} mm seviyesinde kesit yok. Ayrık gövdeleri ayrı yükleyin.")
        a = f.reshape(-1, 3)
        b = np.roll(f, -1, axis=1).reshape(-1, 3)
        mask = (a[:, 2] < d) != (b[:, 2] < d)
        a, b = a[mask], b[mask]
        # Evaluate shared edges in the same orientation to avoid split endpoints.
        swap = a[:, 2] > b[:, 2]
        a[swap], b[swap] = b[swap].copy(), a[swap].copy()
        pt = a[:, :2]+(b[:, :2]-a[:, :2])*((d-a[:, 2])/(b[:, 2]-a[:, 2]))[:, None]
        seg = np.round(pt, 6).reshape(-1, 2, 2)
        seg = seg[(seg[:, 0] != seg[:, 1]).any(axis=1)]
        edges = sh.multilinestrings(sh.linestrings(seg))
        area = sh.build_area(edges)
        if abs(area.length-edges.length)>=.002:
            # Small self-crossing slivers occur in tessellated bore transitions.
            pp, cuts, dangling, invalid = sh.polygonize_full(sh.get_parts(edges))
            if not invalid.is_empty and cuts.is_empty and dangling.is_empty:
                rings = [Polygon(g.exterior) for g in sh.get_parts(pp)]
                for r in sh.get_parts(invalid):
                    polys = sorted([s for s in sh.get_parts(sh.make_valid(Polygon(r)))
                                    if s.geom_type=="Polygon"],key=lambda x:-x.area)
                    require(polys and sum(q.area for q in polys[1:])<.0001,
                            "İç kesişim çok büyük. STL onarımı gerekiyor.")
                    rings.append(polys[0])
                from functools import reduce
                cleaned = reduce(lambda a,b:a.symmetric_difference(b),rings)
                if cleaned.is_valid and not cleaned.is_empty:
                    self.repaired.append(float(d))
                    return cleaned.simplify(.00002)
        require(not area.is_empty and area.is_valid and abs(area.length-edges.length)<.002,
                f"{d:.3f} mm kesiti açık veya kesişiyor. STL'yi onarın.")
        return area.simplify(.00002, preserve_topology=True)

    def stations(self, lo, hi):
        depth = hi-lo
        eps = min(.0001, depth*.0001)
        ds = np.linspace(lo+eps, hi-eps, max(9, min(65, math.ceil(depth)+1)))
        # Check intermediate CAD stations as well as evenly spaced sections.
        knots = self.levels[(self.levels > lo+eps) & (self.levels < hi-eps)]
        if len(knots) > 48:
            knots = knots[np.linspace(0, len(knots)-1, 48).astype(int)]
        ds = np.unique(np.r_[ds, knots])
        return [(float(d), self.section(float(d))) for d in ds]

    def candidate(self, lo, hi, sections, straight, bias=0.):
        cfg = self.cfg
        if straight:
            # The envelope encloses every sampled profile, including concave details.
            a = b = sh.union_all([p for _, p in sections]).simplify(.001)
        else:
            a, b = sections[0][1], sections[-1][1]
        offset = cfg.kerf/2+bias
        if offset:
            a, b = [g.buffer(offset, join_style="mitre").simplify(.0005) for g in (a,b)]
        sig = signature(sections[0][1])
        require(signature(a) == signature(b) == sig, "Kanal genişliği veya kontur değişimi detayı yok ediyor.")
        paths = [(hole, pair(x, y)) for (hole, x), (_, y) in zip(loops(a), loops(b))]
        for _, wire in paths:
            require(within(project(wire, hi-lo, cfg.towers, self.origin)),
                    "Tel uçları hareket alanını aşıyor.")
        residual = []
        excess = missing = 0.
        for d, target in sections:
            fraction = (d-lo)/(hi-lo)
            cut = area_of(paths, fraction)
            if cfg.kerf:
                cut = cut.buffer(-cfg.kerf/2, quad_segs=12)
            require(signature(cut) == sig and cut.is_valid, "Kanal telafisi kesiti bozdu.")
            # Signed normal-to-section distances, both directions. Positive = surplus foam.
            cloud = []
            for hole, ring in loops(cut):
                pts = samples(ring)
                dev = signed(pts, target)
                cloud.append(np.column_stack([pts, dev]))
            arr = np.vstack(cloud)
            ref = np.vstack([samples(r) for _, r in loops(target)])
            inv = -signed(ref, cut)
            excess = max(excess, float(arr[:, 2].max()), float(inv.max()))
            missing = max(missing, -float(arr[:, 2].min()), -float(inv.min()))
            residual.append((d, arr))
        return Piece(lo, hi, "Paralel" if straight else "Eğimli", paths,
                     sections, excess, missing, residual)

    def fit(self, lo, hi):
        sections = self.stations(lo, hi)
        sig = signature(sections[0][1])
        for d, area in sections:
            if signature(area) != sig:
                raise ValueError(f"{d:.2f} mm'de delik veya ada sayısı değişiyor.")
        options = []
        for straight in ([True] if self.cfg.parallel else [False, True]):
            try:
                piece = self.candidate(lo, hi, sections, straight)
                if piece.missing > .002 and not straight:
                    piece = self.candidate(lo, hi, sections, straight, piece.missing+.003)
                options.append(piece)
                if piece.missing <= .002 and piece.excess <= .005:
                    break
            except (ValueError, sh.errors.GEOSException) as exc:
                reason = str(exc)
        if not options:
            raise ValueError(reason)
        return min(options, key=lambda p: (p.missing > .005, p.excess + 2*p.missing))

    def plan(self, progress=lambda s: None):
        cfg = self.cfg
        # A flat step inside the mesh is a mandatory joint.
        levels = np.unique(np.r_[0., self.d0[self.d0 == self.d1], self.size[2]])
        cuts = []
        for lo, hi in zip(levels, levels[1:]):
            n = math.ceil((hi-lo)/cfg.thickness)
            require(n+len(cuts) <= MAX_PARTS, "96 parçayı aşıyor. Ekseni veya kalınlığı değiştirin.")
            cuts.extend(np.linspace(lo, hi, n+1)[:-1])
        cuts.append(self.size[2])
        queue = list(zip(cuts, cuts[1:]))
        parts = []
        while queue:
            lo, hi = queue.pop(0)
            progress(f"{len(parts)+1:02d} · {lo:.2f}–{hi:.2f} mm  /  Kesitler karşılaştırılıyor")
            require(hi-lo >= cfg.minimum-1e-6,
                    f"{lo:.2f}–{hi:.2f} mm arası çok ince. En ince parça değerini düşürün.")
            error = ""
            try:
                p = self.fit(lo, hi)
                needs_split = p.excess > cfg.target or p.missing > .005
            except (ValueError, sh.errors.GEOSException) as exc:
                error = str(exc)
                needs_split = True
            if needs_split and hi-lo >= 2*cfg.minimum-1e-6 and len(parts)+len(queue)+2 <= MAX_PARTS:
                mid = (hi+lo)/2
                queue[:0] = [(lo, mid), (mid, hi)]
            elif error:
                raise ValueError(f"{lo:.2f}–{hi:.2f} mm • {error} Daha ince parça veya farklı eksen deneyin.")
            else:
                parts.append(p)
        return parts
