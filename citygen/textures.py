"""Процедурные текстуры. python -m citygen.textures

Для каждой поверхности: *_c (цвет), *_n (нормали), для фасадов ещё *_m:
R = стекло, G = шероховатость, B = насколько цвет дома красит стену.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config as C

OUT = C.OUT / "tex"


def noise(n, beta, seed, lo=1, m=None):
    """Бесшовный шум со спектром 1/f^beta, примерно -1..1."""
    m = m or n
    r = np.random.default_rng(seed)
    f = np.hypot(np.fft.fftfreq(n)[:, None] * n, np.fft.rfftfreq(m)[None] * m)
    amp = np.where(f < lo, 0, 1 / np.maximum(f, 1) ** beta)
    a = np.fft.irfft2(amp * np.exp(2j * np.pi * r.random(f.shape)), (n, m))
    return a / (a.std() * 2.5)


def save(name, rgb, size=None, q=86):
    im = Image.fromarray((np.clip(rgb, 0, 1) * 255 + .5).astype("uint8"))
    if size:
        im = im.resize(size, Image.LANCZOS)
    im.save(OUT / f"{name}.webp", quality=q, method=5)


def normal(h, px_per_m):
    """h в метрах -> карта нормалей OpenGL."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2 * px_per_m
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2 * px_per_m
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


class Facade:
    """Холст 4 пролёта x R этажей. Координаты: метры от левого нижнего угла."""

    def __init__(self, bay, floor, rows=4, ppm=None):
        self.bay, self.floor, self.rows = bay, floor, rows
        self.W, self.H = 2048, 512 * rows
        self.sx, self.sy = self.W / (4 * bay), self.H / (rows * floor)
        s = (self.H, self.W)
        self.c = np.ones(s + (3,))
        self.h, self.glass = np.zeros(s), np.zeros(s)
        self.rough, self.tint = np.full(s, .88), np.ones(s)

    def box(self, x, y, w, h):
        a = lambda v, k, m: int(np.clip(round(v * k), 0, m))
        y0, y1 = a(self.rows * self.floor - y - h, self.sy, self.H), a(self.rows * self.floor - y, self.sy, self.H)
        return slice(y0, y1), slice(a(x, self.sx, self.W), a(x + w, self.sx, self.W))

    def put(self, x, y, w, h, color=None, z=None, glass=None, rough=None, tint=None):
        s = self.box(x, y, w, h)
        if color is not None: self.c[s] = color
        if z is not None: self.h[s] = z
        if glass is not None: self.glass[s] = glass
        if rough is not None: self.rough[s] = rough
        if tint is not None: self.tint[s] = tint

    def window(self, x, y, w, h, r, panes=2, frame=(.86, .86, .84), depth=-.12, sill=True):
        """Утопленное окно с рамой, створками и шторами."""
        self.put(x - .03, y - .03, w + .06, h + .06, (.55, .54, .52), depth, 0, .8, .4)
        self.put(x, y, w, h, frame, depth + .03, 0, .45, 0)
        t = .07
        pw = (w - t) / panes
        dark = np.array([.075, .085, .095]) * r.uniform(.7, 1.5)
        for k in range(panes):
            gx, gw = x + t + k * pw, pw - t
            self.put(gx, y + t, gw, h - 2 * t, dark, depth, 1, .06, 0)
            if r.random() < .6:  # шторы по краям
                cw = gw * r.uniform(.25, .75)
                s = self.box(gx if k == 0 else gx + gw - cw, y + t, cw, h - 2 * t)
                n = s[1].stop - s[1].start
                fold = .8 + .2 * np.sin(np.arange(n) * .35)
                self.c[s] = np.array([.42, .40, .36]) * fold[None, :, None] * r.uniform(.5, 1)
        if sill:
            self.put(x - .06, y - .09, w + .12, .06, (.62, .63, .64), .05, 0, .5, 0)
            s = self.box(x, y - .55, w, .45)  # потёки под окном
            self.c[s] *= np.linspace(.9, 1, s[0].stop - s[0].start)[:, None, None]

    def finish(self, name, seed, grain=.05, dirt=.10):
        fine, big = noise(self.H, .35, seed, 20, self.W), noise(self.H, 1.5, seed + 1, 2, self.W)
        wall = 1 - self.glass
        self.c *= (1 + (fine * grain + big * dirt) * wall)[..., None]
        self.h += fine * .0025 * wall
        size = (1024, 256 * self.rows)
        save(name + "_c", self.c, size)
        save(name + "_n", normal(self.h, (self.sx + self.sy) / 2), size, 90)
        save(name + "_m", np.stack([self.glass, self.rough, self.tint], -1), size)


def bricks(f, bw=.26, bh=.075):
    H, W = f.h.shape
    y, x = np.mgrid[0:H, 0:W]
    rows = round(f.rows * f.floor / bh / 2) * 2
    cols = round(4 * f.bay / bw)
    v, u = y / H * rows, x / W * cols
    row = np.floor(v).astype(int)
    u = u + (row % 2) * .5
    joint = ((v % 1) < .14) | ((u % 1) < .045)
    rnd = np.random.default_rng(5).normal(1, .07, (rows, cols + 1))
    f.c[:] = (rnd[row, np.floor(u).astype(int) % cols] * np.where(joint, .78, .97))[..., None]
    f.h[:] = np.where(joint, -.006, 0)


def facades():
    r = np.random.default_rng(11)
    # панельная девятиэтажка / хрущёвка
    f = Facade(3.0, 2.8)
    f.c[:] = .93
    for i in range(4):
        for j in range(4):
            f.put(i * 3, j * 2.8, 3, .035, (.42, .41, .39), -.02, tint=.5)
            f.put(i * 3, j * 2.8, .035, 2.8, (.5, .49, .47), -.02, tint=.5)
            w = (1.5, 1.5, 2.0, 1.3)[i]
            f.window(i * 3 + 1.5 - w / 2, j * 2.8 + .85, w, 1.45, r, 3 if w > 1.8 else 2,
                     (.88, .88, .86) if r.random() < .75 else (.45, .33, .22))
    f.finish("panel", 1, .08, .15)
    f = Facade(3.0, 2.8)
    bricks(f)
    for i in range(4):
        for j in range(4):
            w = (1.4, 1.8, 1.4, 1.2)[i]
            f.put(i * 3 + 1.4 - w / 2, j * 2.8 + 2.3, w + .2, .16, (.72, .71, .69), .01, tint=.2)
            f.window(i * 3 + 1.5 - w / 2, j * 2.8 + .85, w, 1.45, r)
    f.finish("brick", 3, .03)
    # штукатурка с наличниками
    f = Facade(3.2, 3.3)
    for i in range(4):
        for j in range(4):
            x, y = i * 3.2 + .9, j * 3.3 + .85
            f.put(i * 3.2, j * 3.3 + 3.14, 3.2, .16, (.97,) * 3, .05, tint=.15)
            f.put(x - .16, y - .12, 1.72, 2.12, (.97,) * 3, .05, tint=.12)
            f.put(x - .24, y + 2.0, 1.88, .14, (.97,) * 3, .11, tint=.1)
            f.put(x, y - .62, 1.4, .42, .95, .025)
            f.window(x, y, 1.4, 1.85, r)
    f.finish("plaster", 5, .02, .08)
    # офис: ленты остекления и композитные панели
    f = Facade(3.0, 3.4)
    f.c[:] = .9
    f.rough[:] = .42
    for i in range(4):
        for j in range(4):
            f.put(i * 3, j * 3.4, 3, .02, (.3,) * 3, -.02)
            f.put(i * 3, j * 3.4 + .8, 3, .02, (.3,) * 3, -.02)
            f.put(i * 3, j * 3.4, .02, .8, (.3,) * 3, -.02)
            f.window(i * 3, j * 3.4 + .82, 3, 2.56, r, 2, (.2, .21, .22), -.05, False)
    f.finish("office", 7, .015, .04)
    # сайдинг частных домов
    f = Facade(3.4, 2.8)
    y = np.arange(f.H) / f.sy % .2 / .2
    f.c[:] = (.97 - .22 * (y > .93))[:, None, None]
    f.h[:] = (.016 * y)[:, None]
    for i in range(4):
        for j in range(4):
            if i != 2 or j % 2:
                f.put(i * 3.4 + .98, j * 2.8 + .83, 1.44, 1.54, (.95,) * 3, .03, tint=0)
                f.window(i * 3.4 + 1.1, j * 2.8 + .95, 1.2, 1.3, r)
    f.finish("siding", 9, .02, .07)
    # профлист: гаражи, склады
    f = Facade(4.0, 3.5)
    x = np.arange(f.W) / f.sx % .25 / .25
    prof = np.clip(np.minimum(x, 1 - x) * 8 - 1, 0, 1)
    f.h[:] = prof * .03
    f.c[:] = (.82 + .13 * prof)[None, :, None]
    f.rough[:] = .5
    f.finish("metal", 13, .02, .13)
    f = Facade(3.0, 2.8)
    f.finish("blank", 15, .04, .12)
    # первый этаж с витринами
    f = Facade(3.2, 3.6, 1)
    f.c[:] = .78
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    signs = [("ПРОДУКТЫ", (.05, .33, .16)), ("АПТЕКА", (.04, .36, .30)),
             ("КАФЕ", (.36, .10, .07)), ("ЦВЕТЫ", (.38, .09, .24))]
    for i, (word, col) in enumerate(signs):
        x = i * 3.2
        f.put(x + .12, .35, 2.96, 2.35, (.17,) * 3, -.05, 0, .4, 0)
        if i % 2:  # дверь
            f.put(x + .2, .06, 1.05, 2.6, (.11, .12, .13), -.10, 1, .08, 0)
            f.put(x + 1.12, .95, .05, .5, (.7,) * 3, .02, 0, .3, 0)
            f.put(x + 1.35, .5, 1.65, 2.12, (.13, .13, .13), -.08, 1, .06, 0)
        else:
            for k in range(2):
                f.put(x + .2 + k * 1.43, .5, 1.36, 2.12, (.12, .12, .12), -.08, 1, .06, 0)
        f.put(x + .12, 2.82, 2.96, .6, col, .10, 0, .45, 0)
        s = f.box(x + .12, 2.82, 2.96, .6)
        im = Image.new("L", (s[1].stop - s[1].start, s[0].stop - s[0].start))
        d = ImageDraw.Draw(im)
        d.text((im.width / 2, im.height / 2), word, 255, ImageFont.truetype(font, 52), anchor="mm")
        a = np.asarray(im)[..., None] / 255
        f.c[s] = f.c[s] * (1 - a) + .93 * a
    f.finish("shop", 17, .03, .06)


def surface(name, c, h, metres, size=1024):
    save(name + "_c", c, (size, size))
    save(name + "_n", normal(h, c.shape[0] / metres), (size, size), 90)


def grounds():
    """Все плитки 5x5 м: делят 500 м нацело, швов между тайлами нет."""
    N = 1024
    g = lambda *a, **k: noise(N, *a, **k)
    col = lambda rgb, v: np.array(rgb)[None, None] * v[..., None]
    grain, mid, big = g(.05, 1, lo=60), g(.8, 2, lo=8), g(1.6, 3)
    crack = np.abs(g(1.5, 4, lo=3))
    c = 1 + grain * .28 + mid * .10 + big * .08 - .35 * (crack < .007)
    surface("asphalt", col((.235, .235, .24), c), grain * .003 - .004 * (crack < .007), 5)
    # тротуарная плитка 25x12.5 см
    y, x = np.mgrid[0:N, 0:N] / N
    v, u = y * 40, x * 20
    row = v.astype(int)
    u = u + (row % 2) * .5
    j = ((v % 1) < .08) | ((u % 1) < .04)
    tone = np.random.default_rng(6).normal(1, .07, (40, 21))[row, u.astype(int) % 20]
    c = np.where(j, .62, tone) + grain * .08 + big * .07
    surface("paving", col((.50, .47, .44), c), np.where(j, -.006, 0) + grain * .0008, 5)
    # крупные плиты площади 1x1 м
    k = ((x * 5 % 1) < .012) | ((y * 5 % 1) < .012)
    tone = np.random.default_rng(8).normal(1, .05, (5, 5))[(y * 5).astype(int), (x * 5).astype(int)]
    surface("plaza", col((.55, .53, .51), np.where(k, .55, tone) + grain * .09 + big * .05),
            np.where(k, -.006, 0) + grain * .0006, 5)
    blade = noise(N, .25, 21, 40) + .6 * g(.7, 22, lo=10)
    patch = g(1.7, 23)
    c = col((.155, .235, .070), 1 + blade * .42 + patch * .18)
    c += np.array([.05, .02, 0]) * np.clip(patch, 0, 1)[..., None]
    surface("grass", c, blade * .02, 5)
    mix = np.clip(patch * .8 + mid * .8 + .5, 0, 1)[..., None]
    c = c * mix * 1.1 + col((.33, .30, .25), 1 + grain * .25 + mid * .15) * (1 - mix)
    surface("yard", c, blade * .012 * mix[..., 0] + grain * .003, 5)
    # щебень: ячейки Вороного
    from scipy.spatial import cKDTree
    pts = np.random.default_rng(9).random((5200, 2))
    tr = cKDTree(pts, boxsize=1)
    d, i = tr.query(np.stack([x, y], -1).reshape(-1, 2), k=2)
    edge = np.clip((d[:, 1] - d[:, 0]) * N / 4, 0, 1).reshape(N, N)
    tone = np.random.default_rng(10).normal(1, .18, 5200)[i[:, 0]].reshape(N, N)
    surface("gravel", col((.40, .375, .35), tone * (.35 + .65 * edge)), edge * .02, 5)
    # шпалы: полотно 2.7 м, по длине 9 шпал на 5 м
    f = y * 9 % 1
    s = (np.abs(f - .5) < .2) & (np.abs(x - .5) < .48)
    base = col((.40, .375, .35), tone * (.35 + .65 * edge))
    surface("sleepers", np.where(s[..., None], col((.47, .45, .42), 1 + grain * .15 + mid * .1), base),
            np.where(s, .05, edge * .02), 5)
    seam = (x * 5 % 1) < .012
    surface("bitumen", col((.20, .20, .205), 1 + grain * .3 + big * .22 - .3 * seam),
            grain * .002 + .004 * seam, 5)
    rib = np.clip(1 - np.abs(x * 10 % 1 - .5) * 14, 0, 1)
    surface("roofmetal", col((.88, .88, .88), 1 - .15 * rib + big * .07 + grain * .02), rib * .03, 5)
    surface("concrete", col((.58, .57, .55), 1 + grain * .10 + mid * .08 + big * .10), grain * .001, 5)
    bark = noise(N, .9, 31, 4)
    st = np.asarray(Image.fromarray(bark[:, :].astype("float32")).resize((N, N // 5))).repeat(5, 0)[:N]
    st = np.pad(st, ((0, N - st.shape[0]), (0, 0)), mode="wrap")
    surface("bark", col((.30, .27, .235), 1 + st * .45 + grain * .1), st * .015, 2, 512)
    # берёза: белая кора с тёмными чёрточками
    b = noise(N, 1.1, 33, 5)
    dark = np.clip((np.asarray(Image.fromarray(b.astype("float32")).resize((N // 5, N), Image.BILINEAR)
                               .resize((N, N), Image.BILINEAR)) - .35) * 3, 0, 1)
    surface("birch", col((.74, .72, .67), (1 + grain * .06 + mid * .08) * (1 - .85 * dark)), dark * -.004, 2, 512)


def leaves():
    """Карточки листвы: ветка с листьями, хвойная лапа, цветущая ветка сакуры."""
    S = 1024

    def shape(im, cx, cy, ang, L, w, colr):
        t = np.linspace(0, np.pi, 9)
        px = np.concatenate([np.cos(t), np.cos(t[::-1])]) * L / 2 + L / 2
        py = np.concatenate([np.sin(t), -np.sin(t[::-1])]) * w / 2
        ca, sa = np.cos(ang), np.sin(ang)
        im.polygon([(cx + a * ca - b * sa, cy + a * sa + b * ca) for a, b in zip(px, py)], fill=colr)
        im.line([(cx, cy), (cx + L * .9 * ca, cy + L * .9 * sa)],
                fill=tuple(int(v * .8) for v in colr[:3]) + (255,), width=2)

    def card(name, seed, bg, draw):
        im = Image.new("RGBA", (S, S), bg + (0,))
        draw(ImageDraw.Draw(im), np.random.default_rng(seed))
        im.resize((512, 512), Image.LANCZOS).save(OUT / f"{name}.webp", quality=88, method=5, exact=True)

    def twigs(d, r, n, wood):
        ends = []
        for a in np.linspace(-2.7, -.45, n):
            x, y = S / 2, S * .97
            for _ in range(14):
                a += r.normal(0, .13)
                x2, y2 = x + 62 * np.cos(a), y + 62 * np.sin(a)
                if not (60 < x2 < S - 60 and 60 < y2): break
                d.line([(x, y), (x2, y2)], fill=wood, width=6)
                x, y = x2, y2
                ends.append((x, y, a))
        return ends

    def broad(d, r):
        for x, y, a in twigs(d, r, 7, (74, 60, 44, 255)):
            for _ in range(9):
                k, warm = r.uniform(.62, 1.15), r.uniform(0, 22)
                shape(d, x + r.normal(0, 30), y + r.normal(0, 30), a + r.normal(0, 1.1),
                      r.uniform(46, 78), r.uniform(26, 42),
                      (int(74 * k + warm), int(108 * k), int(38 * k), 255))

    needle = (46, 78, 46)

    def fir(d, r):
        def spray(x, y, a, L, w):
            n = int(L / 7)
            d.line([(x, y), (x + L * np.cos(a), y + L * np.sin(a))], fill=(66, 52, 38, 255), width=6)
            for i in range(n):
                t = i / n
                px, py = x + L * t * np.cos(a), y + L * t * np.sin(a)
                for s in (-1, 1):
                    b = a + s * r.uniform(.8, 1.1)
                    ln = w * (1 - t * .55) * r.uniform(.8, 1.1)
                    k = r.uniform(.6, 1.15)
                    d.line([(px, py), (px + ln * np.cos(b), py + ln * np.sin(b))],
                           fill=tuple(int(v * k) for v in needle) + (255,), width=8)
        spray(S / 2, S * .98, -np.pi / 2, S * .92, 40)
        for t in np.linspace(.06, .85, 10):
            for s in (-1, 1):
                spray(S / 2, S * (.98 - .92 * t), -np.pi / 2 + s * 1.0, S * .52 * (1 - t * .75), 38)

    # металлическая секция забора 2.5 x 1.7 м
    im = Image.new("RGBA", (512, 348), (58, 66, 62, 0))
    d = ImageDraw.Draw(im)
    ink = (58, 66, 62, 255)
    for x in range(8, 512, 25):
        d.rectangle((x, 12, x + 5, 330), fill=ink)
    for y in (30, 300):
        d.rectangle((0, y, 512, y + 8), fill=(70, 78, 74, 255))
    d.rectangle((0, 0, 11, 348), fill=(48, 55, 52, 255))
    im.resize((512, 256), Image.LANCZOS).save(OUT / "fence.webp", quality=88, method=5, exact=True)
    card("leaf_broad", 41, (74, 104, 40), broad)
    card("leaf_fir", 42, (40, 68, 42), fir)
    needle = (72, 94, 92)
    card("leaf_blue", 43, needle, fir)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(3) as ex:
        for j in [ex.submit(f) for f in (facades, grounds, leaves)]:
            j.result()
    print("текстуры:", sum(p.stat().st_size for p in OUT.iterdir()) // 1024, "КБ")
