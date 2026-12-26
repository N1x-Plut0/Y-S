"""Карта участка для освещения: R видимая доля неба у земли, G высота земли, B трава."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

from . import config as C
from .mesh import polygons

CROWN = {"tree_a": 3.0, "tree_b": 3.1, "tree_c": 2.2, "fir": 1.9, "fir_blue": 1.9}


def _raster(geoms, n, half, values=None):
    """Полигоны в сетку n x n; строка 0 это север."""
    im = Image.new("F", (n, n))
    d = ImageDraw.Draw(im)
    k = n / (2 * half)
    px = lambda ring: [((x + half) * k, (half - y) * k) for x, y in np.asarray(ring.coords)[:, :2]]
    for i, g in enumerate(geoms):
        for p in polygons(g):
            v = 1. if values is None else float(values[i])
            if p.interiors:  # дырки возвращают прежнее значение
                keep = Image.new("1", (n, n))
                kd = ImageDraw.Draw(keep)
                kd.polygon(px(p.exterior), fill=1)
                for h in p.interiors:
                    kd.polygon(px(h), fill=0)
                im.paste(v, (0, 0), keep)
            else:
                d.polygon(px(p.exterior), fill=v)
    return np.asarray(im)


def openness(height, step=1., reach=48, dirs=16):
    """Доля неба над точкой с учётом домов вокруг, вес по косинусу."""
    H = height.astype("f4")
    n = H.shape[0]
    P = np.pad(H, reach)
    out = np.zeros_like(H)
    dist = np.unique(np.round(np.geomspace(1, reach / step, 13))).astype(int)
    for a in np.arange(dirs) * 2 * np.pi / dirs:
        top = np.zeros_like(H)
        for d in dist:
            i, j = int(round(np.sin(a) * d)), int(round(np.cos(a) * d))
            q = P[reach + i:reach + i + n, reach + j:reach + j + n]
            np.maximum(top, q / (d * step), out=top)
        out += 1 / (1 + top * top)
    return out / dirs


def build(path, T, G, S, trees, half=C.PILOT):
    n = 2 * half  # 1 м на пиксель для домов
    parts = [s for s in S if s.min == 0]
    order = sorted(parts, key=lambda s: s.h)
    H = _raster([s.poly for s in order], n, half, [s.h for s in order])
    sky = openness(H)
    # внутри контура дома берём значение ближайшей точки снаружи: его читают стены
    inside = nd.binary_dilation(H > .5)
    idx = nd.distance_transform_edt(inside, return_distances=False, return_indices=True)
    sky = sky[tuple(idx)]
    # кроны пропускают часть света
    m = 2 * n
    crowns = Image.new("L", (m, m))
    d = ImageDraw.Draw(crowns)
    for k, R in CROWN.items():
        for x, y, _, _, s in trees.get(k, []):
            cx, cy, r = (x + half) * 2, (half - y) * 2, R * s * 2
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    shade = nd.gaussian_filter(np.asarray(crowns, "f4") / 255, 2.6)
    sky = nd.gaussian_filter(np.asarray(Image.fromarray(sky).resize((m, m), Image.BILINEAR)), 1) * (1 - .42 * shade)
    c = (np.arange(m) + .5) / 2 - half
    X, Y = np.meshgrid(c, -c)
    z = T.height(X, Y) + C_LEVEL
    low, rng = float(z.min()), float(np.ptp(z)) or 1.
    grass = _raster([G.surf["grass"].buffer(-.12)], m, half) + .5 * _raster([G.surf["yard"].buffer(-.12)], m, half)
    solid = _raster([s.poly.buffer(.15) for s in parts], m, half) > 0
    grass = np.where(solid, 0, grass)
    img = np.stack([sky, (z - low) / rng, grass], -1)
    Image.fromarray((np.clip(img, 0, 1) * 255 + .5).astype("u1"), "RGB").save(path, lossless=True, quality=80, method=4)
    k = np.arange(-half, half + 1, C.CELL)
    zz = T.height(*np.meshgrid(k, k))
    return ({"file": path.name, "low": round(low, 3), "range": round(rng, 3)},
            {"cell": C.CELL, "n": len(k), "z": zz.ravel().round(3).tolist()})


C_LEVEL = .06  # между проезжей частью и тротуаром
