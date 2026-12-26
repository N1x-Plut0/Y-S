"""Земля: разбиение на поверхности без наложений, бордюры, разметка, рельсы."""
import numpy as np
import shapely
import shapely.ops
from shapely import STRtree

from . import config as C
from .mesh import polygons, triangulate

WIDTH = {"trunk": 14, "primary": 14, "secondary": 12, "tertiary": 9, "residential": 7,
         "unclassified": 6.5, "living_street": 5.5, "service": 4.5}
SUBWIDTH = {"driveway": 3.5, "parking_aisle": 5.5, "alley": 3.5}
WALK = {"sidewalk": 3.0}
CURB = .12
# высота поверхности над рельефом
LEVEL = {"asphalt": 0, "sleepers": .1, "gravel": .06}


def road_width(p):
    if p["width_rules"]:
        return p["width_rules"][0]["value"]
    w = SUBWIDTH.get(p["subclass"]) or WIDTH.get(p["class"])
    if w and w >= 9 and any(
            (r.get("when") or {}).get("heading") == "backward" and r["access_type"] == "denied"
            for r in p["access_restrictions"] or []):
        w *= .55  # одностороннее полотно
    return w


class Ground:
    def __init__(self, L, terrain, area):
        """L: слои {имя: (свойства, геометрии в координатах сцены)}, area: Polygon."""
        self.T, self.area = terrain, area
        seg, sg = L["segment"]
        hit = shapely.intersects(sg, area.buffer(30))
        self.seg = [(p, g) for p, g, h in zip(seg, sg, hit) if h and not self._hidden(p)]
        U = lambda x: shapely.union_all(np.array(x, object), grid_size=.01) if len(x) else shapely.Polygon()
        self.roads = [(p, g, road_width(p)) for p, g in self.seg
                      if p["subtype"] == "road" and p["class"] in WIDTH]
        road = U([g.buffer(w / 2, quad_segs=5) for _, g, w in self.roads])
        road = road.buffer(3, quad_segs=4).buffer(-3, quad_segs=4)  # скругление углов перекрёстков
        ip, ig = L["infrastructure"]
        near = shapely.intersects(ig, area)
        park = U([g for p, g, h in zip(ip, ig, near) if h and p["class"] == "parking" and "Polygon" in g.geom_type])
        walk, plain, dirt, self.cross = [], [], [], []
        centre = shapely.Point(0, 0)
        for p, g in self.seg:
            if p["subtype"] != "road":
                continue
            if p["subclass"] in ("crosswalk", "cycle_crossing"):
                self.cross.append(g)
            elif p["class"] in ("footway", "cycleway", "steps", "pedestrian"):
                s = [r["value"] for r in p["road_surface"] or []]
                # покрытие из данных; если его нет, в центре плитка, дальше асфальт
                tiled = "paving_stones" in s or (not s and g.distance(centre) < 220)
                (walk if tiled else plain).append(g.buffer(WALK.get(p["subclass"], 2.4) / 2, cap_style="square"))
            elif p["class"] in ("path", "track"):
                dirt.append(g.buffer(.9))
        lp, lg = L["land_use"]
        near = shapely.intersects(lg, area)
        lu = lambda *cl: U([g.buffer(0) for p, g, h in zip(lp, lg, near)
                            if h and p["class"] in cl and "Polygon" in g.geom_type])
        rail = [g for p, g in self.seg if p["subtype"] == "rail"]
        self.rails = rail
        wp, wg = L["water"]
        self.water = U([g for p, g in zip(wp, wg) if "Polygon" in g.geom_type and g.intersects(area)])
        ballast = U([g.buffer(2.6, cap_style="flat") for g in rail])
        yards = lu("commercial", "retail", "industrial", "garages", "railway", "construction")
        # порядок = приоритет
        order = [("water", self.water), ("asphalt", U([road, park])), ("gravel", ballast),
                 ("plaza", lu("pedestrian")), ("paving", U(walk)), ("walk", U(plain)), ("dirt", U(dirt)),
                 ("court", lu("pitch", "playground", "track")), ("grass", lu("grass", "park", "flowerbed")),
                 ("asphalt2", yards)]
        used, self.surf = shapely.Polygon(), {}
        for name, g in order:
            g = shapely.set_precision(g.intersection(area), .01)
            self.surf[name] = shapely.difference(g, used, grid_size=.01)
            used = shapely.union(used, g, grid_size=.01)
        self.surf["yard"] = shapely.difference(area, used, grid_size=.01)
        self.low = self.surf["asphalt"]
        self.road = road
        # ограждения: разрывы у ворот и там, где проходят дороги и дорожки
        keep = lambda c: [(p, g) for p, g in zip(ip, ig) if p["class"] == c and g.intersects(area)]
        gaps = U([g.buffer(2.2) for c in ("gate", "lift_gate") for _, g in keep(c)] + [road, *walk, *plain, *dirt])
        self.fences = []
        for c in ("fence", "wall", "hedge"):
            for p, g in keep(c):
                g = g.exterior if g.geom_type == "Polygon" else g
                for q in shapely.get_parts(g.intersection(area).difference(gaps)):
                    if q.geom_type == "LineString" and q.length > 1.2:
                        self.fences.append((c, p.get("height") or {"fence": 1.7, "wall": 2.1, "hedge": 1.0}[c], q))

    @staticmethod
    def _hidden(p):
        """Тоннели, мосты над улицами и крытые проходы не кладём на землю."""
        return any(f in ("is_tunnel", "is_covered") for r in (p["road_flags"] or []) + (p["rail_flags"] or [])
                   for f in r["values"])

    MAT = {"dirt": "gravel", "court": "court", "asphalt2": "asphalt"}

    def level(self, name):
        return {"asphalt": 0, "gravel": .06, "water": .05}.get(name, CURB)

    def build(self, B, box, col=None):
        """Поверхности внутри box: в видимый накопитель B и в столкновения col."""
        T = self.T
        x0, y0, x1, y1 = box.bounds
        s = C.CELL
        cells = []
        for x in np.arange(x0, x1, s):
            for y in np.arange(y0, y1, s):
                cells += [[(x, y), (x + s, y), (x + s, y + s)], [(x, y), (x + s, y + s), (x, y + s)]]
        cells = shapely.polygons(np.array(cells))
        for name, g in self.surf.items():
            g = shapely.make_valid(g.intersection(box))
            pieces = np.array(polygons(g), object)
            if not len(pieces):
                continue
            a, b = STRtree(cells).query(pieces, "intersects")
            xy, _ = triangulate(shapely.intersection(pieces[a], cells[b]))
            z = T.height(xy[..., 0], xy[..., 1]) + self.level(name)
            # высота на границе ячеек должна браться изнутри треугольника: TIN непрерывен, это верно
            pos = np.concatenate([xy, z[..., None]], -1)
            nrm = T.normal(xy[..., 0], xy[..., 1])
            mat = self.MAT.get(name, name)
            uv = np.stack([xy[..., 0] - x0, xy[..., 1] - y0], -1) / 5
            B.tris(mat, pos, uv, nrm)
            if col is not None:
                col.tris("col", pos)
        self._curbs(B, box)
        self._marks(B, box)
        self._rails(B, box)
        self._fountains(B, box, col)
        self._fences(B, box, col)

    def _fences(self, B, box, col):
        for kind, h, line in self.fences:
            for ln in shapely.get_parts(line.intersection(box)):
                if ln.geom_type != "LineString" or ln.length < .5:
                    continue
                p = shapely.get_coordinates(shapely.segmentize(ln, 2.5))
                a, b = p[:-1], p[1:]
                f = lambda q, d: np.column_stack([q, self.T.height(q[:, 0], q[:, 1]) + d])
                quad = np.stack([f(a, 0), f(b, 0), f(b, CURB + h), f(a, CURB + h)], 1)
                if col is not None:
                    col.quads("col", quad)
                    col.quads("col", quad[:, ::-1])
                l = np.linalg.norm(b - a, axis=1)
                s = np.concatenate([[0], np.cumsum(l)])
                if kind == "fence":
                    u = s / 2.5
                    o = np.zeros(len(a))
                    B.quads("fence", quad, np.stack([np.stack([u[:-1], o], -1), np.stack([u[1:], o], -1),
                                                    np.stack([u[1:], o + 1], -1), np.stack([u[:-1], o + 1], -1)], 1))
                    continue
                for x, y, w in zip(a, b, l):
                    if w < .05: continue
                    c = (x + y) / 2
                    z = float(self.T.height(*c))
                    if kind == "wall":
                        B.box("concrete", (*c, z - .2), (y - x) / w, (w, .16, h + .3), .2)
                    else:
                        B.box("grass", (*c, z), (y - x) / w, (w + .3, .8, h + CURB), .2, color=(.62, .7, .6))

    def _strip(self, B, mat, line, half, dz, step=5., uvlen=None, thick=0., color=(1, 1, 1)):
        """Лента вдоль линии на рельефе; thick > 0 добавляет боковины."""
        if line.length < .3:
            return
        n = max(1, int(np.ceil(line.length / step)))
        base = np.union1d(np.linspace(0, line.length, n + 1),
                          shapely.line_locate_point(line, shapely.points(shapely.get_coordinates(line))))
        base = base[np.concatenate([[True], np.diff(base) > .02])]
        if len(base) < 2:
            return
        p = shapely.get_coordinates(shapely.line_interpolate_point(line, base))
        d = np.gradient(p, axis=0)
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        nrm = np.stack([-d[:, 1], d[:, 0]], 1) * half
        l, r = p + nrm, p - nrm
        z = self.T.height(p[:, 0], p[:, 1]) + dz
        Lp, Rp = np.column_stack([l, z]), np.column_stack([r, z])
        v = base / (uvlen or 5)
        q = np.stack([Rp[:-1], Rp[1:], Lp[1:], Lp[:-1]], 1)
        o = np.zeros(len(v) - 1)
        uv = np.stack([np.stack([o + 1, v[:-1]], -1), np.stack([o + 1, v[1:]], -1),
                       np.stack([o, v[1:]], -1), np.stack([o, v[:-1]], -1)], 1)
        B.quads(mat, q, uv, color=color)
        if thick:
            dn = np.array([0, 0, thick])
            B.quads(mat, np.stack([Lp[:-1], Lp[1:], Lp[1:] - dn, Lp[:-1] - dn], 1), color=color)
            B.quads(mat, np.stack([Rp[1:], Rp[:-1], Rp[:-1] - dn, Rp[1:] - dn], 1), color=color)

    def _curbs(self, B, box):
        """Бордюрный камень по краю проезжей части."""
        inner = box.buffer(-.01)
        for poly in polygons(self.low):
            for ring in [poly.exterior, *poly.interiors]:
                line = shapely.LineString(ring.coords).intersection(inner)
                line = line.difference(self.area.boundary.buffer(.05))
                if not line.is_empty:
                    line = shapely.line_merge(line) if line.geom_type != "LineString" else line
                for part in shapely.get_parts(line):
                    if part.geom_type == "LineString" and part.length > .4:
                        self._strip(B, "concrete", part.simplify(.04), .09, CURB + .012, 12, thick=CURB + .05)

    def _marks(self, B, box):
        W = (.86, .86, .84)
        cross = shapely.union_all([g.buffer(3.2, cap_style="flat") for g in self.cross]) if self.cross else shapely.Polygon()
        main = [(p, g, w) for p, g, w in self.roads if p["class"] in ("trunk", "primary", "secondary", "tertiary")]
        geoms = np.array([g.buffer(w / 2 + 1.5, cap_style="flat") for _, g, w in self.roads if w >= 5], object)
        for p, g, w in main:
            if not g.intersects(box):
                continue
            # убираем разметку на перекрёстках: там, где линию накрывают поперечные улицы
            hits = [q for q in geoms if q.intersects(g) and q.intersection(g).length < 30
                    and not q.contains(g)]
            free = g.difference(shapely.union_all([cross, *hits]))
            for part in shapely.get_parts(free):
                if part.geom_type != "LineString" or part.length < 8:
                    continue
                part = part.intersection(box)
                for ln in shapely.get_parts(part):
                    if ln.geom_type != "LineString" or ln.length < 3:
                        continue
                    if w >= 12:
                        for o in (-.15, .15):
                            self._strip(B, "paint", ln.offset_curve(o), .06, .02, color=W)
                        lanes = (-w / 4, w / 4)
                    elif w > 7.5:
                        lanes = (0,)
                    else:
                        lanes = (0,) if w > 6.5 else ()
                    for o in lanes:
                        off = ln.offset_curve(o) if o else ln
                        for q in shapely.get_parts(off):
                            for s in np.arange(1, q.length - 3, 8):
                                self._strip(B, "paint", shapely.ops.substring(q, s, s + 3), .06, .02, color=W)
        for g in self.cross:
            for q in shapely.get_parts(shapely.intersection(g, self.road)):
                if q.geom_type != "LineString" or q.length < 2.5 or not box.contains(q.centroid):
                    continue
                for k, s in enumerate(np.arange(.5, q.length - .4, 1.0)):
                    a, b = (shapely.get_coordinates(q.interpolate(t))[0] for t in (s, s + .1))
                    d = (b - a) / max(np.linalg.norm(b - a), 1e-9)
                    n = np.array([-d[1], d[0]])
                    ln = shapely.LineString([a - n * 1.9, a + n * 1.9])
                    self._strip(B, "paint", ln, .25, .02, color=W if k % 2 else (.80, .62, .10))

    def _rails(self, B, box):
        for g in self.rails:
            for ln in shapely.get_parts(g.intersection(box)):
                if ln.geom_type != "LineString":
                    continue
                self._strip(B, "sleepers", ln, 1.35, .12, 5, 5)
                for o in (-.76, .76):  # колея 1520
                    for q in shapely.get_parts(ln.offset_curve(o)):
                        self._strip(B, "steel", q, .036, .28, 12, thick=.16, color=(.42, .36, .32))

    def _fountains(self, B, box, col):
        for poly in polygons(self.water):
            c = poly.centroid
            if not box.contains(c) or poly.area > 2000:
                continue
            z = float(self.T.height(c.x, c.y))
            rim = shapely.difference(poly.buffer(.45), poly)
            xy, _ = triangulate(rim)
            top = np.concatenate([xy, np.full(xy.shape[:2] + (1,), z + .62)], -1)
            B.tris("concrete", top, xy / 5)
            for ring, sg in ((poly.buffer(.45).exterior, 1), (poly.exterior, -1)):
                p = np.array(shapely.geometry.polygon.orient(shapely.Polygon(ring)).exterior.coords)
                a, b = (p[:-1], p[1:]) if sg > 0 else (p[1:], p[:-1])
                f = lambda q, h: np.column_stack([q, np.full(len(q), z + h)])
                quad = np.stack([f(a, -.3), f(b, -.3), f(b, .62), f(a, .62)], 1)
                B.quads("concrete", quad)
                if col is not None:
                    col.quads("col", quad)
            xy, _ = triangulate(poly)
            B.tris("water", np.concatenate([xy, np.full(xy.shape[:2] + (1,), z + .46)], -1), xy / 5)
