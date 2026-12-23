"""Карта покрытия исходных данных: docs/stage1/*.png."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import shapely
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.colors import LightSource
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from . import config as C, geo

INK, INK2 = "#191919", "#666666"
CATS = [("#257de0", "этажность или высота известна"),
        ("#f47230", "известен только тип, высоту оцениваю"),
        ("#00b894", "только контур, высоту оцениваю")]
WIDTH = {"trunk": 2.2, "primary": 2, "secondary": 1.5, "tertiary": 1.1,
         "residential": .6, "unclassified": .6, "living_street": .6, "service": .3}
PLACES = [("Краеведческий музей", 632722, 5202089), ("Собор Рождества Христова", 633909, 5201159),
          ("Площадь Ленина и вокзал", 631326, 5201876), ("Чехов-центр", 632337, 5202023),
          ("Музей «Победа»", 633911, 5201314), ("Парк Гагарина, озеро", 633565, 5202815),
          ("Горный воздух", 635589, 5201864), ("Сити Молл", 632698, 5195557)]


def rings(geoms):
    return [np.asarray(p.exterior.coords) for p in shapely.get_parts(geoms)
            if p.geom_type == "Polygon"]


def lines(geoms):
    return [np.asarray(p.coords) for p in shapely.get_parts(geoms) if p.geom_type == "LineString"]


def draw(path, view, title, labels, scale):
    bp, bg = geo.load("building")
    sp, sg = geo.load("segment")
    wp, wg = geo.load("water")
    lp, lg = geo.load("land")
    ip, ig = geo.load("infrastructure")
    z, ext = geo.dem()
    x0, y0, x1, y1 = view
    fig, ax = plt.subplots(figsize=(11, 11 * (y1 - y0) / (x1 - x0) + 1.1), dpi=170)
    shade = LightSource(315, 45).hillshade(z, vert_exag=2, dx=30, dy=30)
    ax.imshow(shade, extent=ext, cmap="gray", vmin=-1.2, vmax=1.05, zorder=0)
    wood = [p["class"] in ("wood", "forest") for p in lp]
    ax.add_collection(PolyCollection(rings(lg[wood]), fc="#cfd8c8", ec="none", alpha=.55, zorder=1))
    ax.add_collection(PolyCollection(rings(wg), fc="#b6d5f8", ec="none", zorder=2))
    ax.add_collection(LineCollection(lines(wg), colors="#9dc8f7", lw=.6 * scale, zorder=2))
    for cls, w in WIDTH.items():
        m = [p["subtype"] == "road" and p["class"] == cls for p in sp]
        ax.add_collection(LineCollection(lines(sg[m]), colors="#ffffff", lw=w * scale, zorder=3))
    rail = [p["subtype"] == "rail" for p in sp]
    ax.add_collection(LineCollection(lines(sg[rail]), colors=INK2, lw=.9 * scale, zorder=3))
    lift = [p["subtype"] == "aerialway" for p in ip]
    ax.add_collection(LineCollection(lines(ig[lift]), colors=INK, lw=1, ls="--", zorder=5))
    cat = np.array([0 if p["num_floors"] or p["height"] else 1 if p["class"] else 2 for p in bp])
    for i, (color, _) in enumerate(CATS):
        ax.add_collection(PolyCollection(rings(bg[cat == i]), fc=color, ec=color, lw=.15, zorder=4))
    for (name, x, y), (dx, dy) in zip(PLACES, labels):
        if x0 < x < x1 and y0 < y < y1:
            ax.annotate(name, (x, y), (dx, dy), textcoords="offset points", fontsize=9.5, color=INK,
                        weight="bold", zorder=9, ha="left" if dx >= 0 else "right",
                        path_effects=[pe.withStroke(linewidth=3, foreground="white")],
                        arrowprops=dict(arrowstyle="-", color=INK, lw=.9))
            ax.plot(x, y, "o", ms=6, mfc=INK, mec="white", mew=1.4, zorder=8)
    km = 1000 if x1 - x0 > 5000 else 200
    bx, by = x0 + (x1 - x0) * .04, y0 + (y1 - y0) * .03
    ax.plot([bx, bx + km], [by, by], color=INK, lw=3, zorder=9)
    ax.text(bx, by + (y1 - y0) * .008, "1 км" if km == 1000 else "200 м", fontsize=9, zorder=9,
            path_effects=[pe.withStroke(linewidth=3, foreground="white")])
    ax.set(xlim=(x0, x1), ylim=(y0, y1), xticks=[], yticks=[])
    ax.set_aspect("equal")
    ax.set_title(title, loc="left", fontsize=15, color=INK, weight="bold", pad=10)
    handles = [Patch(color=c, label=f"{t} ({(cat == i).sum()})") for i, (c, t) in enumerate(CATS)]
    handles += [Line2D([], [], color=INK2, label="железная дорога"),
                Line2D([], [], color=INK, ls="--", label="канатные дороги")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, -.01), ncol=3, frameon=False,
              fontsize=9.5, labelcolor=INK, title="Здания (число по всей области)", title_fontsize=9.5)
    fig.text(.5, .045, "© OpenStreetMap contributors, Overture Maps Foundation · Copernicus DEM © DLR/Airbus, ESA",
             ha="center", fontsize=7.5, color=INK2)
    fig.savefig(path, bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    import sys
    out = C.ROOT / "docs" / "stage1"
    out.mkdir(parents=True, exist_ok=True)
    off = [(20, 45), (35, -45), (-30, -35), (-30, 40), (45, 5), (35, 40), (15, 30), (30, 25)]
    if "center" not in sys.argv:
        draw(out / "city.png", geo.bounds(), "Южно-Сахалинск: что есть в данных", off, .7)
    if "city" not in sys.argv:
        draw(out / "center.png", (631000, 5200700, 634300, 5203400), "Центр города",
             [(20, 45), (-30, -35), (15, -50), (-30, 40), (-40, 35), (30, 40), (0, 0), (0, 0)], 2.2)
