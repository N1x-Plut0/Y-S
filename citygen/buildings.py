"""Здания: высоты, стиль, стены с окнами, балконы, крыши."""
import hashlib

import numpy as np
import shapely
from shapely.geometry.polygon import orient

from .mesh import polygons, triangulate

# материал: ширина пролёта с окном, высота этажа
STYLE = {"panel": (3.0, 2.8), "brick": (3.0, 2.8), "plaster": (3.2, 3.3), "office": (3.0, 3.4),
         "siding": (3.4, 2.8), "metal": (4.0, 3.5), "shop": (3.2, 3.6)}
PAINT = {
    "panel": ["#d9d2c3", "#e3c9a2", "#c9d3d6", "#d8b79a", "#cfd6c4", "#e6e1d6", "#b9c7d4", "#e0a98a"],
    "brick": ["#c98a6b", "#e2dccf", "#b9745a", "#d9c7a8", "#d6d0c6"],
    "plaster": ["#e3c78f", "#e6d8bd", "#d9a78a", "#cdd6c9", "#e8dcc6", "#c6d0d8", "#dfc0a8"],
    "office": ["#c9ccce", "#8e979d", "#dcd8d0", "#a88c78", "#6f7f8c"],
    "siding": ["#e4dcc6", "#c7d2c0", "#b8c9d6", "#d9b48f", "#e8e6e0", "#a9b98f"],
    "metal": ["#b9c0c4", "#8fa3b0", "#a9b7a2", "#c9bfa8", "#7d8c99"],
}
ROOF = ["#7a3b32", "#3d5a48", "#5b6670", "#6d4a3a", "#8a8f93", "#2f4a63"]
MONUMENTS = ["В.И.Ленину"]  # в данных это контур здания, ставим памятник
GLAZED = ["apartments", "residential", "dormitory"]


def rgb(h):
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return tuple(np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4))


def rng(p):
    return np.random.default_rng(int(hashlib.md5(p["id"].encode()).hexdigest()[:12], 16))


def floors_of(p, area):
    """(этажи, известны ли они из данных)."""
    if p.get("num_floors"):
        return int(p["num_floors"]), True
    c = p.get("class")
    if c == "apartments": return 5 if area > 500 else 3, False
    if c in ("school", "hospital", "college", "university", "public", "office", "hotel", "library"):
        return 3, False
    if c in ("kindergarten", "commercial", "retail", "civic", "train_station"):
        return 2 if area > 250 else 1, False
    if c in ("house", "detached", "semidetached_house"): return 2 if area > 110 else 1, False
    if c in ("garage", "garages", "shed", "service", "roof", "carport", "guardhouse"): return 1, False
    if c in ("industrial", "warehouse"): return 2, False
    return (1 if area < 150 else 2 if area < 900 else 3), False


def style_of(p, floors, area, r):
    c, s = p.get("class"), p.get("subtype")
    if c in ("garage", "garages", "warehouse", "industrial", "shed", "carport", "storage_tank"): return "metal"
    if c in ("house", "detached", "semidetached_house"): return "siding"
    if c == "apartments" or s == "residential":
        return "plaster" if floors <= 4 else ("panel" if r.random() < .62 or floors > 10 else "brick")
    if c in ("train_station", "library", "public") or s in ("civic", "education", "medical", "transportation"):
        return "plaster"
    if c in ("commercial", "retail", "office", "hotel"):
        return "office" if (floors >= 3 or area > 1200) and r.random() < .6 else "plaster"
    if area < 60: return "metal"
    return ("plaster", "brick", "metal")[r.integers(3)] if floors <= 3 else "panel"


class Spec:
    """Одна часть здания: контур, низ и верх над землёй."""

    def __init__(self, props, poly, terrain, parent=None):
        r = rng(parent or props)
        base = parent or props
        merged = {**base, **{k: v for k, v in props.items() if v is not None}}
        merged["class"], merged["subtype"] = base.get("class"), base.get("subtype")
        self.p, self.poly, self.r = merged, orient(poly), r
        self.id = base["id"]
        A = poly.area
        self.floors, self.known = floors_of(merged, A)
        self.style = style_of(merged, floors_of(base, A)[0] if parent else self.floors, A, r)
        self.color = rgb(PAINT[self.style][r.integers(len(PAINT[self.style]))])
        self.roofc = rgb(ROOF[r.integers(len(ROOF))])
        self.seed = float(r.integers(1, 4096))
        fh = STYLE[self.style][1]
        self.plinth = .5 if self.style in ("panel", "brick", "plaster") else .15
        self.fh = fh
        self.min = 0.
        if merged.get("min_height"):
            self.min = float(merged["min_height"])
        elif merged.get("min_floor"):
            self.min = self.plinth + merged["min_floor"] * fh
        self.h = float(merged["height"]) if merged.get("height") else self.plinth + self.floors * fh
        self.h = max(self.h, self.min + .5)
        xy = shapely.get_coordinates(poly)
        z = terrain.height(xy[:, 0], xy[:, 1])
        self.z0, self.zmin = float(z.max()) + .12, float(z.min())
        area_r = shapely.minimum_rotated_rectangle(poly)
        self.rect = area_r if poly.area / max(area_r.area, .1) > .86 and not poly.interiors else None
        shop = base.get("class") in ("retail", "commercial") or (
            base.get("class") == "apartments" and r.random() < .28)
        self.shop = shop and self.min == 0 and self.style in ("plaster", "brick", "panel") and self.floors > 0 and A > 60
        pitched = self.style == "siding" or (self.style in ("plaster", "brick") and self.floors <= 5 and r.random() < .75)
        shape = merged.get("roof_shape")
        self.pitched = self.rect is not None and shape != "flat" and self.min == 0 and not (parent and A < 40) \
            and (shape in ("gabled", "hipped") or pitched) and A < 2500
        self.gabled = shape == "gabled" or (shape is None and self.style == "siding")


def specs(L, terrain, area):
    """Все части зданий, чей центр лежит в area."""
    bp, bg = L["building"]
    pp, pg = L["building_part"]
    tree = shapely.STRtree(pg)
    out = []
    ok = shapely.within(shapely.centroid(bg), area)
    for p, g in zip(np.array(bp, object)[ok], bg[ok]):
        if p["is_underground"] or (p["names"] or {}).get("primary") in MONUMENTS:
            continue
        g = shapely.make_valid(g)
        parts = []
        if p["has_parts"]:
            for i in tree.query(g, "intersects"):
                if pg[i].intersection(g).area > .6 * pg[i].area and not pp[i].get("is_underground"):
                    parts.append((pp[i], pg[i]))
        rest = g
        if parts:
            cover = shapely.union_all([q.buffer(.05) for _, q in parts])
            rest = g.difference(cover)
            rest = rest.buffer(-.4).buffer(.4)
        items = [(p, q, None) for q in polygons(rest)] + [(a, q, p) for a, b in parts for q in polygons(b)]
        for a, q, parent in items:
            q = q.simplify(.15)
            if q.area > 3 and q.is_valid:
                out.append(Spec(a, q, terrain, parent))
    return out


def _ring_edges(ring):
    p = np.asarray(ring.coords)[:, :2]
    a, b = p[:-1], p[1:]
    k = np.linalg.norm(b - a, axis=1) > .05
    return a[k], b[k]


def _walls(B, mat, a, b, z0, z1, uv0, uv1, S, color=None):
    """Вертикальные полосы: z и v скаляры, u задаётся по рёбрам."""
    n = len(a)
    if not n or z1 - z0 < .02:
        return
    f = lambda q, z: np.column_stack([q, np.full(n, z)])
    quad = np.stack([f(a, z0), f(b, z0), f(b, z1), f(a, z1)], 1)
    u0, u1 = uv0[0], uv1[0]
    v0, v1 = np.full(n, uv0[1]), np.full(n, uv1[1])
    uv = np.stack([np.stack([u0, v0], -1), np.stack([u1, v0], -1),
                   np.stack([u1, v1], -1), np.stack([u0, v1], -1)], 1)
    B.quads(mat, quad, uv, color=S.color if color is None else color, seed=S.seed)


GREY = rgb("#8b8782")
WHITE = rgb("#e9e7e1")


def build(B, S, detail=True, col=None):
    bay, _ = STYLE[S.style]
    fh, z = S.fh, S.z0
    top = z + S.h
    rings = [S.poly.exterior, *S.poly.interiors]
    ea, eb = (np.concatenate(v) for v in zip(*[_ring_edges(r) for r in rings]))
    ln = np.linalg.norm(eb - ea, axis=1)
    n = np.round(ln / bay)
    blank = (ln < bay * .72) | (n < 1)
    off = S.r.integers(0, 4, len(ln)).astype(float)
    u0, u1 = off, off + np.maximum(n, 1)
    base = z + S.min
    if S.p.get("class") in ("roof", "carport"):  # навес: крыша на столбах
        _flat_roof(B, S, top, .25, detail, soffit=True)
        for q in np.asarray(shapely.segmentize(S.poly, 7).exterior.coords)[:-1]:
            B.box("concrete", (*q[:2], S.zmin - .2), (1, 0), (.2, .2, top - S.zmin), color=GREY)
        return
    start = base
    if S.min == 0:
        lo = S.zmin - .6
        ul = ln / 5
        _walls(B, "concrete", ea, eb, lo, z + S.plinth, (ul * 0, 0), (ul, (z + S.plinth - lo) / 5), S,
               GREY if S.style != "metal" else S.color)
        start = z + S.plinth
    # v сдвинут так, чтобы ряды окон совпадали с этажами
    body = top - start
    nf = max(1, round(body / fh))
    rows = [(S.style, start, top, 0., float(nf))]
    if S.shop and nf >= 1 and detail is not None:
        cut = start + body / nf
        rows = [("shop", start, cut, 0., 1.)] + ([(S.style, cut, top, 1., float(nf))] if nf > 1 else [])
    for mat, zl, zh, v0, v1 in rows:
        w = ~blank
        _walls(B, mat, ea[w], eb[w], zl, zh, (u0[w], v0), (u1[w], v1), S)
        w = blank
        k = ln[w] / 12
        _walls(B, "blank", ea[w], eb[w], zl, zh, (k * 0, zl / 11.2), (k, zh / 11.2), S)
    if col is not None:
        nn = len(ea)
        f = lambda q, h: np.column_stack([q, np.full(nn, h)])
        lo = S.zmin - .6 if S.min == 0 else base
        col.quads("col", np.stack([f(ea, lo), f(eb, lo), f(eb, top + .5), f(ea, top + .5)], 1))
        xy, _ = triangulate(S.poly)
        col.tris("col", np.concatenate([xy, np.full(xy.shape[:2] + (1,), top)], -1))
    if S.min > 0:
        xy, _ = triangulate(S.poly)
        B.tris("concrete", np.concatenate([xy[:, ::-1], np.full(xy.shape[:2] + (1,), base)], -1), color=GREY)
    if S.pitched:
        _pitched(B, S, top)
    else:
        _flat_roof(B, S, top, .5 if S.floors > 1 else .3, detail)
    if not detail:
        return
    if S.style == "plaster" and S.floors >= 2 and not S.pitched:
        _cornice(B, S, top - .15, .35, .3)
    if S.min == 0 and S.style in ("panel", "brick", "plaster") and S.p.get("class") in GLAZED:
        _balconies(B, S, ea, eb, ln, n, blank, start, body / nf, nf)
        _entrances(B, S, ea, eb, ln, z)


def _flat_roof(B, S, top, par, detail, soffit=False):
    xy, _ = triangulate(S.poly)
    flat = lambda t, h: np.concatenate([t, np.full(t.shape[:2] + (1,), h)], -1)
    B.tris("bitumen", flat(xy, top), xy / 5)
    if soffit:
        B.tris("concrete", flat(xy[:, ::-1], top - .25), color=GREY)
    ea, eb = (np.concatenate(v) for v in zip(*[_ring_edges(r) for r in [S.poly.exterior, *S.poly.interiors]]))
    l = np.linalg.norm(eb - ea, axis=1) / 12
    _walls(B, "blank", ea, eb, top - (.25 if soffit else 0), top + par, (l * 0, 0), (l, par / 11), S)
    inner = S.poly.buffer(-.28, join_style="mitre")
    if not detail or inner.is_empty:
        return
    for q in polygons(inner):
        a, b = _ring_edges(orient(q).exterior)
        l = np.linalg.norm(b - a, axis=1) / 12
        _walls(B, "blank", b, a, top, top + par, (l * 0, 0), (l, par / 11), S)
    xy, _ = triangulate(S.poly.difference(inner))
    B.tris("steel", flat(xy, top + par), xy / 5, color=rgb("#8a8d90"))
    if S.p.get("class") in GLAZED and S.floors >= 5 and S.rect is not None:
        c, ax, L, W = _rect_axes(S.rect)
        for t in np.arange(-L / 2 + 8, L / 2 - 6, 15):
            B.box("blank", (*(c + ax * t), top), ax, (2.6, 2.2, 2.0 if S.floors > 5 else 1.1), .08, color=S.color)


def _rect_axes(rect):
    p = np.asarray(rect.exterior.coords)[:4]
    e = [p[1] - p[0], p[2] - p[1]]
    l = [np.linalg.norm(v) for v in e]
    k = int(l[1] > l[0])
    return p.mean(0), e[k] / l[k], l[k], l[1 - k]


def _pitched(B, S, top):
    """Двускатная или вальмовая крыша по описанному прямоугольнику, со свесом."""
    c, ax, L, W = _rect_axes(S.rect)
    ay = np.array([-ax[1], ax[0]])
    o = .5
    L2, W2 = L / 2 + o, W / 2 + o
    rise = W2 * (.62 if S.gabled else .42)
    drop = o * rise / W2
    ridge = L2 if S.gabled else max(L2 - W2, .05)
    P = lambda s, t, h: np.array([*(c + ax * s + ay * t), top + h])
    A, D, E, F = P(-L2, -W2, -drop), P(L2, -W2, -drop), P(L2, W2, -drop), P(-L2, W2, -drop)
    r0, r1 = P(-ridge, 0, rise - drop), P(ridge, 0, rise - drop)
    sl = np.hypot(W2, rise) / 5
    uv = [[-L2 / 5, 0], [L2 / 5, 0], [ridge / 5, sl], [-ridge / 5, sl]]
    B.quads("roofmetal", [[A, D, r1, r0], [E, F, r0, r1]], [uv, uv], color=S.roofc)
    if S.gabled:
        zb = top - drop
        for s in (-1, 1):
            w = [P(s * L / 2, -s * W / 2, 0), P(s * L / 2, s * W / 2, 0), P(s * L / 2, 0, rise * (W / 2) / W2)]
            B.tris("blank", [w], [[[0, 0], [W / 12, 0], [W / 24, .2]]], color=S.color)
    else:
        uw = [[-W2 / 5, 0], [W2 / 5, 0], [0, sl]]
        B.tris("roofmetal", [[D, E, r1], [F, A, r0]], [uw, uw], color=S.roofc)
    # подшивка свеса и лобовая доска
    B.quads("blank", [[F, E, D, A]], color=WHITE)
    if S.floors >= 2 and not S.gabled:
        for t in np.linspace(-ridge * .6, ridge * .6, max(1, int(ridge / 9))):
            q = c + ax * t + ay * W2 * .35
            B.box("brick", (*q, top + rise * .35), ax, (.9, .6, rise * .65 + .3), .1, color=rgb("#b9745a"))


def _cornice(B, S, z, out, h):
    big = S.poly.buffer(out, join_style="mitre")
    for q in polygons(big):
        a, b = _ring_edges(orient(q).exterior)
        l = np.linalg.norm(b - a, axis=1) / 5
        _walls(B, "blank", a, b, z, z + h, (l * 0, 0), (l, .06), S, WHITE)
    xy, _ = triangulate(big.difference(S.poly))
    f = lambda t, h: np.concatenate([t, np.full(t.shape[:2] + (1,), h)], -1)
    B.tris("steel", f(xy, z + h), color=rgb("#8a8d90"))
    B.tris("blank", f(xy[:, ::-1], z), color=WHITE)


def _balconies(B, S, ea, eb, ln, n, blank, start, fh, nf):
    if S.floors < 3:
        return
    pat = S.r.integers(3)
    tone = [WHITE, S.color, rgb("#9db0bd"), rgb("#c98a6b")][S.r.integers(4)]
    for a, b, l, k, bl in zip(ea, eb, ln, n, blank):
        k = int(k)
        if bl or k < 5:
            continue
        d = (b - a) / l
        out = np.array([d[1], -d[0]])  # наружу для обхода против часовой
        w = l / k
        for i in range(1, k - 1):
            if (i + pat) % 4 not in (0, 1):
                continue
            for f in range(1, nf):
                c = a + d * (i + .5) * w + out * .5
                z = start + f * fh
                B.box("concrete", (*c, z), d, (w * .94, 1.0, .12), .2, True, color=GREY)
                half = d * w * .47
                m = a + d * (i + .5) * w
                path = np.array([m - half, m - half + out, m + half + out, m + half])
                _screen(B, "blank", path, z + .12, z + 1.07, tone, 0., inside=True)
                if S.r.random() < .55:  # остеклён
                    _screen(B, "glass", path, z + 1.07, z + fh, (1, 1, 1), S.seed + i + f * 7)


def _screen(B, mat, path, z0, z1, color, seed, inside=False):
    """Ограждение балкона: три вертикальные грани по ломаной."""
    a, b = path[:-1], path[1:]
    f = lambda q, h: np.column_stack([q, np.full(len(q), h)])
    quad = np.stack([f(a, z0), f(b, z0), f(b, z1), f(a, z1)], 1)
    u = np.linalg.norm(b - a, axis=1) / (2.8 if mat == "glass" else 12)
    v = 1 if mat == "glass" else .08
    uv = np.stack([np.stack([u * 0, u * 0], -1), np.stack([u, u * 0], -1),
                   np.stack([u, u * 0 + v], -1), np.stack([u * 0, u * 0 + v], -1)], 1)
    B.quads(mat, quad, uv, color=color, seed=seed)
    if inside:
        B.quads(mat, quad[:, ::-1], uv[:, ::-1], color=color, seed=seed)


def _entrances(B, S, ea, eb, ln, z):
    """Подъезды на самой длинной стороне."""
    if S.shop:
        return
    i = int(np.argmax(ln))
    a, b, l = ea[i], eb[i], ln[i]
    if l < 9:
        return
    d = (b - a) / l
    out = np.array([d[1], -d[0]])
    for t in np.arange(min(7, l / 2), l - 3, 15.):
        c = a + d * t
        B.box("steel", (*(c + out * .03), z), d, (1.5, .12, 2.15), color=rgb("#5a4a3f"))
        B.box("concrete", (*(c + out * .8), z + 2.45), d, (2.6, 1.7, .16), .2, True, color=GREY)
        B.box("concrete", (*(c + out * .8), z - .4), d, (2.6, 1.6, .55), .2, color=GREY)
