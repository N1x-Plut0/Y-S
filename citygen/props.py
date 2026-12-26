"""Модели реквизита и деревьев, расстановка по городу."""
import numpy as np
import shapely

from . import config as C
from .buildings import rgb
from .mesh import Builder, polygons

UP = np.array([0, 0, 1.])


def tube(B, mat, path, radii, sides=8, color=(1, 1, 1), vlen=2., cap=True):
    """Труба переменного радиуса по точкам path, гладкие нормали."""
    path, radii = np.asarray(path, float), np.asarray(radii, float)
    d = np.gradient(path, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    ref = np.array([1, 0, 0.]) if abs(d[0, 0]) < .8 else np.array([0, 1., 0])
    rings, nr = [], []
    a = np.linspace(0, 2 * np.pi, sides + 1)
    for p, t, r in zip(path, d, radii):
        u = np.cross(t, ref); u /= np.linalg.norm(u)
        v = np.cross(t, u)
        n = np.cos(a)[:, None] * u + np.sin(a)[:, None] * v
        rings.append(p + n * r); nr.append(n)
    rings, nr = np.array(rings), np.array(nr)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]) / vlen
    uu = np.linspace(0, max(1, round(radii[0] * 6)), sides + 1)
    q, n, uv = [], [], []
    for i in range(len(path) - 1):
        for j in range(sides):
            ix = [(i, j), (i, j + 1), (i + 1, j + 1), (i, j), (i + 1, j + 1), (i + 1, j)]
            q.append([rings[k] for k in ix]); n.append([nr[k] for k in ix])
            uv.append([(uu[k[1]], s[k[0]]) for k in ix])
    B.tris(mat, np.array(q).reshape(-1, 3, 3), np.array(uv).reshape(-1, 3, 2),
           np.array(n).reshape(-1, 3, 3), color=color)
    if cap:
        c = path[-1]
        B.tris(mat, [[c, rings[-1][j], rings[-1][j + 1]] for j in range(sides)], color=color)


def _cards(B, mat, pts, size, r, center, spread, droop=0.):
    """Карточки листвы с нормалями от центра кроны: мягкий объёмный свет."""
    q, n = [], []
    for p in pts:
        a = r.uniform(0, 2 * np.pi)
        side = np.array([np.cos(a), np.sin(a), 0])
        up = (p - center) * np.array([1, 1, .6]) / spread + UP * (.7 - droop) + r.normal(0, .35, 3)
        up -= side * up.dot(side)
        up /= np.linalg.norm(up)
        s = size * r.uniform(.8, 1.25)
        b = p - up * s * .35
        q.append([b - side * s / 2, b + side * s / 2, b + side * s / 2 + up * s, b - side * s / 2 + up * s])
        m = (p - center) / spread + UP * .45
        n.append(m / np.linalg.norm(m))
    q, n = np.array(q), np.array(n)
    ix = [0, 1, 2, 0, 2, 3]
    uv = np.tile(np.array([[0, 0], [1, 0], [1, 1], [0, 1.]])[ix], (len(q), 1, 1))
    B.tris(mat, q[:, ix].reshape(-1, 3, 3), uv.reshape(-1, 3, 2),
           np.repeat(n, 6, 0).reshape(-1, 3, 3), color=(1, 1, 1))


def broadleaf(seed, height, crown, cards, size, bark=(1, 1, 1), low=False, wood="bark"):
    r = np.random.default_rng(seed)
    B = Builder()
    tips = []

    def grow(p, d, L, rad, depth):
        n = 4 if depth == 0 else 3
        path, radii = [p], [rad * (1.35 if depth == 0 else 1)]
        for i in range(n):
            d = d + r.normal(0, .035 if depth == 0 else .17, 3) + UP * (.05 if depth else 0)
            d /= np.linalg.norm(d)
            p = p + d * L / n
            path.append(p); radii.append(rad * (1 - .45 * (i + 1) / n))
            if depth: tips.append(p)
        if not low or depth < 1:
            tube(B, wood, path, radii, 8 - 2 * depth if not low else 4, bark, cap=False)
        if depth < 2:
            k = 6 if depth == 0 else 4
            for j in range(k):
                a = 2 * np.pi * (j + r.uniform(-.3, .3)) / k
                o = np.array([np.cos(a), np.sin(a), r.uniform(.35, 1.0)])
                q = path[-1] if depth == 0 and j > 3 else path[-1 - (j % 2)]
                nd = o / np.linalg.norm(o) * .8 + d * .35
                grow(q, nd / np.linalg.norm(nd), L * r.uniform(.5, .72), rad * .5, depth + 1)

    grow(np.zeros(3) - UP * .2, UP.copy(), height * .42, height * .013 + .04, 0)
    tips = np.array(tips)
    c = tips.mean(0)
    k = r.choice(len(tips), cards)
    pts = tips[k] + r.normal(0, .06 * crown, (cards, 3))
    sc = np.array([crown / 2, crown / 2, height * .33])
    e = (pts - c) / sc
    m = np.linalg.norm(e, axis=1, keepdims=True)
    pts = c + e / np.maximum(m, 1) * sc
    pts[:, 2] = np.maximum(pts[:, 2], height * .27)
    _cards(B, "leaf_broad", pts, size, r, c, crown / 2)
    return B


def conifer(seed, height, low=False, leaf="leaf_fir"):
    r = np.random.default_rng(seed)
    B = Builder()
    tube(B, "bark", [UP * -.2, UP * height * .5, UP * height * .98], [height * .017, height * .01, .02],
         4 if low else 8, (.75, .7, .68), cap=False)
    q, n = [], []
    layers = 12 if low else 34
    for i in range(layers):
        t = i / (layers - 1)
        z = height * (.10 + .86 * t)
        R = height * .21 * (1 - t) ** .85 + .22
        k = 6 if low else int(9 - 3 * t)
        for j in range(k):
            a = 2 * np.pi * j / k + i * 2.4 + r.normal(0, .15)
            o = np.array([np.cos(a), np.sin(a), 0]); s = np.array([-o[1], o[0], 0])
            L = R * r.uniform(.85, 1.15)
            b, e = UP * z, UP * (z - L * r.uniform(.2, .5)) + o * L
            w = L * (.75 if low else .62)
            q.append([b - s * w, b + s * w, e + s * w, e - s * w])
            m = o + UP * .7
            n.append(m / np.linalg.norm(m))
    q, n = np.array(q), np.array(n)
    ix = [0, 1, 2, 0, 2, 3]
    uv = np.tile(np.array([[0, 0], [1, 0], [1, 1], [0, 1.]])[ix], (len(q), 1, 1))
    B.tris(leaf, q[:, ix].reshape(-1, 3, 3), uv.reshape(-1, 3, 2),
           np.repeat(n, 6, 0).reshape(-1, 3, 3))
    return B


def lamp():
    B = Builder()
    c = rgb("#5d6468")
    tube(B, "steel", [[0, 0, -.3], [0, 0, 1.1]], [.10, .10], 10, c)
    tube(B, "steel", [[0, 0, 1.0], [0, 0, 7.6], [.25, 0, 8.25], [.9, 0, 8.55], [1.8, 0, 8.65]],
         [.075, .055, .05, .045, .04], 8, c)
    B.box("steel", (2.05, 0, 8.58), (1, 0), (.8, .26, .1), color=rgb("#41474a"))
    B.quads("lamp", [[(1.7, .1, 8.575), (2.4, .1, 8.575), (2.4, -.1, 8.575), (1.7, -.1, 8.575)]])
    return B


def bench():
    B = Builder()
    w, m = rgb("#8a5a35"), rgb("#2f3335")
    for x in (-.7, .7):
        B.box("steel", (x, 0, 0), (1, 0), (.06, .42, .42), color=m)
        B.box("steel", (x, -.22, .4), (1, 0), (.06, .05, .45), color=m)
    for y in (-.13, 0, .13):
        B.box("wood", (0, y, .42), (1, 0), (1.8, .1, .04), .5, True, color=w)
    for z in (.56, .70):
        B.box("wood", (0, -.19, z), (1, 0), (1.8, .035, .1), .5, True, color=w)
    return B


def bin_():
    B = Builder()
    tube(B, "steel", [[0, 0, 0], [0, 0, .7], [0, 0, .74]], [.19, .22, .23], 12, rgb("#3f4a45"))
    return B


def stop():
    """Остановочный павильон 4x1.5 м, открыт к +y."""
    B = Builder()
    m = rgb("#3b5568")
    for x in (-1.95, 1.95):
        for y in (-.65, .55):
            B.box("steel", (x, y, 0), (1, 0), (.08, .08, 2.45), color=m)
        B.quads("glass", [[(x, -.6, .25), (x, .5, .25), (x, .5, 2.2), (x, -.6, 2.2)]], [[[0, 0], [1, 0], [1, 1], [0, 1]]])
    B.quads("glass", [[(1.9, -.65, .25), (-1.9, -.65, .25), (-1.9, -.65, 2.2), (1.9, -.65, 2.2)]],
            [[[0, 0], [3, 0], [3, 1], [0, 1]]])
    B.box("steel", (0, 0, 2.45), (1, 0), (4.3, 1.8, .12), .2, True, color=m)
    B.box("wood", (0, -.35, .42), (1, 0), (3.2, .4, .05), .5, True, color=rgb("#8a5a35"))
    for x in (-1.3, 0, 1.3):
        B.box("steel", (x, -.35, 0), (1, 0), (.06, .3, .42), color=m)
    tube(B, "steel", [[2.7, .4, 0], [2.7, .4, 2.9]], [.035, .035], 8, rgb("#9aa0a4"))
    B.box("steel", (2.7, .4, 2.35), (1, 0), (.5, .03, .55), color=rgb("#2563a8"))
    return B


def signal():
    B = Builder()
    tube(B, "steel", [[0, 0, -.2], [0, 0, 3.4]], [.06, .06], 8, rgb("#80868a"))
    B.box("steel", (0, .12, 2.5), (1, 0), (.34, .2, .95), color=rgb("#17191a"))
    for z, c in ((3.28, (.9, .03, .02)), (2.98, (.12, .08, .01)), (2.68, (.01, .12, .05))):
        a = np.linspace(0, 2 * np.pi, 13)
        p = [[(0, .225, z), (.11 * np.cos(v), .225, z + .11 * np.sin(v)), (.11 * np.cos(u), .225, z + .11 * np.sin(u))]
             for u, v in zip(a[:-1], a[1:])]
        B.tris("signal", p, color=c)
    return B


MODELS = {
    "tree_a": lambda: broadleaf(3, 9.5, 6.5, 430, 1.2),
    "tree_b": lambda: broadleaf(8, 12.5, 6.8, 480, 1.3, wood="birch"),
    "tree_c": lambda: broadleaf(14, 6.2, 4.8, 340, .95, (.9, .75, .7)),
    "fir": lambda: conifer(5, 11),
    "fir_blue": lambda: conifer(9, 9.5, leaf="leaf_blue"),
    "fir_blue_low": lambda: conifer(9, 9.5, True, "leaf_blue"),
    "tree_a_low": lambda: broadleaf(3, 9.5, 6.5, 36, 3.4, low=True),
    "tree_b_low": lambda: broadleaf(8, 12.5, 6.8, 40, 3.7, low=True, wood="birch"),
    "tree_c_low": lambda: broadleaf(14, 6.2, 4.8, 30, 2.6, (.9, .75, .7), True),
    "fir_low": lambda: conifer(5, 11, True),
    "lamp": lamp, "bench": bench, "bin": bin_, "stop": stop, "signal": signal,
}


def place(L, G, T, area, buildings):
    """{модель: [x, y, z, поворот, масштаб]} в координатах сцены (z вверх)."""
    r = np.random.default_rng(77)
    out = {k: [] for k in MODELS if not k.endswith("_low")}
    solid = shapely.union_all([S.poly.buffer(1.2) for S in buildings] + [G.surf["water"].buffer(1)])
    shapely.prepare(solid)
    paved = shapely.union_all([G.surf[k] for k in ("asphalt", "gravel", "plaza", "paving", "court")]).buffer(.45)
    shapely.prepare(paved)
    taken = []
    surf = {k: G.surf[k] for k in ("asphalt", "gravel")}
    for v in surf.values(): shapely.prepare(v)

    def level(x, y):
        pt = shapely.Point(x, y)
        for k in ("asphalt", "gravel"):
            if surf[k].contains(pt): return G.level(k)
        return .12

    def add(kind, x, y, rot=0., s=1., gap=0., check=True):
        pt = shapely.Point(x, y)
        if not area.contains(pt) or solid.contains(pt) or (check and paved.contains(pt)):
            return False
        if gap and taken and np.min(np.hypot(*(np.array(taken) - (x, y)).T)) < gap:
            return False
        if gap: taken.append((x, y))
        out[kind].append([round(float(v), 3) for v in (x, y, T.height(x, y) + level(x, y), rot, s)])
        return True

    def tree(x, y, park=False, gap=3.):
        k = r.choice(["tree_a", "tree_b", "tree_c", "fir"], p=[.34, .24, .26, .16] if park else [.42, .28, .24, .06])
        if np.hypot(x, y) < 130 and r.random() < .22: k = "fir_blue"  # голубые ели в центре
        return add(k, x, y, r.uniform(0, 6.28), r.uniform(.78, 1.18), gap)

    lp, lg = L["land"]
    for p, g in zip(lp, lg):
        if not g.intersects(area):
            continue
        if p["class"] == "tree" and g.geom_type == "Point":
            tree(g.x, g.y)
        elif p["class"] == "tree_row" and "Line" in g.geom_type:
            for s in np.arange(2, g.length, 6):
                q = g.interpolate(s); tree(q.x, q.y)
    parks = shapely.union_all([g.buffer(0) for p, g in zip(*L["land_use"]) if p["class"] == "park" and g.intersects(area)])
    woods = shapely.union_all([g.buffer(0) for p, g in zip(lp, lg) if p["class"] in ("wood", "forest") and "Polygon" in g.geom_type and g.intersects(area)])

    def scatter(g, density, park, gap):
        for q in polygons(g):
            shapely.prepare(q)
            x0, y0, x1, y1 = q.bounds
            n = r.poisson(density * (x1 - x0) * (y1 - y0))
            for x, y in np.column_stack([r.uniform(x0, x1, n), r.uniform(y0, y1, n)]):
                if q.contains(shapely.Point(x, y)):
                    tree(x, y, park, gap)
    scatter(woods, 1 / 40, True, 4)
    scatter(parks.intersection(area), 1 / 110, True, 5.5)
    scatter(G.surf["grass"].buffer(-1.0), 1 / 170, False, 6)
    scatter(G.surf["yard"].buffer(-1.5), 1 / 520, False, 6)

    # фонари вдоль улиц, плафон к дороге
    for p, g, w in G.roads:
        if p["class"] in ("primary", "secondary", "tertiary", "residential") and g.intersects(area):
            step = 32
            for i, s in enumerate(np.arange(step / 2, g.length, step)):
                a, b = (np.array(g.interpolate(t).coords[0]) for t in (s, min(s + .5, g.length)))
                d = (b - a) / max(np.linalg.norm(b - a), 1e-9)
                for side in ((1, -1) if w >= 12 else ((1,) if i % 2 else (-1,))):
                    n = np.array([-d[1], d[0]]) * side
                    q = a + n * (w / 2 + .9)
                    if not G.road.contains(shapely.Point(q)):
                        add("lamp", *q, float(np.arctan2(-n[1], -n[0])), 1, 0, False)
    ip, ig = L["infrastructure"]
    kerb = G.road.buffer(.5)
    shapely.prepare(kerb)
    shapely.prepare(G.road)
    lines = [g for _, g, w in G.roads if w >= 6.5]
    walks = [g for p, g in G.seg if p["class"] in ("footway", "pedestrian")]
    for p, g in zip(ip, ig):
        if g.geom_type != "Point" or not area.contains(g):
            continue
        near = min(lines, key=g.distance)
        q = near.interpolate(near.project(g))
        ang = float(np.arctan2(q.y - g.y, q.x - g.x))
        if p["class"] == "bench":
            f = min(walks, key=g.distance); q = f.interpolate(f.project(g))
            add("bench", g.x, g.y, float(np.arctan2(q.y - g.y, q.x - g.x)) - np.pi / 2, 1, 0, False)
        elif p["class"] == "waste_basket":
            add("bin", g.x, g.y, 0, 1, 0, False)
        elif p["class"] == "bus_stop" and g.distance(near) < 25:
            w = next(w for _, l, w in G.roads if l is near)
            d = np.array([np.cos(ang), np.sin(ang)])
            c = np.array(q.coords[0]) - d * (w / 2 + 2.2)
            if not any(np.hypot(c[0] - o[0], c[1] - o[1]) < 14 for o in out["stop"]):
                add("stop", *c, ang - np.pi / 2, 1, 0, False)
        elif p["class"] == "traffic_signals":
            for k in range(4):
                a = ang + np.pi / 4 + k * np.pi / 2
                for rr in np.arange(4, 26, .5):
                    x, y = g.x + rr * np.cos(a), g.y + rr * np.sin(a)
                    if not kerb.contains(shapely.Point(x, y)):
                        add("signal", x, y, a + np.pi / 2, 1, 0, False)
                        break
    # деревья не должны расти сквозь фонари и остановки
    hard = np.array([o[:2] for k in ("lamp", "stop", "signal") for o in out[k]])
    for k in ("tree_a", "tree_b", "tree_c", "fir", "fir_blue"):
        out[k] = [o for o in out[k] if np.min(np.hypot(*(hard - o[:2]).T)) > 2.4]
    return out
