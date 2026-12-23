"""Рельеф: сетка 25 м, единая для всего города, в координатах сцены."""
import numpy as np
import shapely
from scipy import ndimage as nd

from . import config as C, geo


class Terrain:
    """Высота берётся по тем же треугольникам, на которые нарезана земля,
    поэтому всё, что стоит на height(), точно касается поверхности."""

    def __init__(self, z, i0, j0):
        self.z, self.i0, self.j0 = z, i0, j0  # z[j, i], узел = (i0+i, j0+j)*CELL
        gy, gx = np.gradient(z, C.CELL)
        self.gx, self.gy = gx, gy

    def _cell(self, x, y):
        fx = np.asarray(x, float) / C.CELL - self.i0
        fy = np.asarray(y, float) / C.CELL - self.j0
        i = np.clip(np.floor(fx).astype(int), 0, self.z.shape[1] - 2)
        j = np.clip(np.floor(fy).astype(int), 0, self.z.shape[0] - 2)
        return i, j, np.clip(fx - i, 0, 1), np.clip(fy - j, 0, 1)

    def height(self, x, y):
        i, j, u, v = self._cell(x, y)
        z = self.z
        a, b, c, d = z[j, i], z[j, i + 1], z[j + 1, i], z[j + 1, i + 1]
        return np.where(u >= v, a + u * (b - a) + v * (d - b), a + v * (c - a) + u * (d - c))

    def normal(self, x, y):
        i, j, u, v = self._cell(x, y)

        def lerp(g):
            return ((g[j, i] * (1 - u) + g[j, i + 1] * u) * (1 - v)
                    + (g[j + 1, i] * (1 - u) + g[j + 1, i + 1] * u) * v)
        n = np.stack([-lerp(self.gx), -lerp(self.gy), np.ones(np.shape(u))], -1)
        return n / np.linalg.norm(n, axis=-1, keepdims=True)


def build():
    x0, y0, x1, y1 = geo.bounds()
    ox, oy = C.ORIGIN
    i0, i1 = int(np.ceil((x0 - ox) / C.CELL)), int(np.floor((x1 - ox) / C.CELL))
    j0, j1 = int(np.ceil((y0 - oy) / C.CELL)), int(np.floor((y1 - oy) / C.CELL))
    dem, ext = geo.dem(C.CELL)
    gx = ox + np.arange(i0, i1 + 1) * C.CELL
    gy = oy + np.arange(j0, j1 + 1) * C.CELL
    col = (gx - ext[0]) / C.CELL - .5
    row = (ext[3] - gy) / C.CELL - .5
    raw = nd.map_coordinates(dem, np.meshgrid(row, col, indexing="ij"), order=1, mode="nearest")
    # DEM видит крыши и кроны: в застройке берём нижнюю огибающую и сильно сглаживаем
    low = nd.gaussian_filter(nd.percentile_filter(raw, 20, size=9), 5)
    soft = nd.gaussian_filter(raw, .8)
    _, g = geo.load("building")
    dens = np.zeros_like(raw)
    c = shapely.get_coordinates(shapely.centroid(g))
    i = np.clip(((c[:, 0] - gx[0]) / C.CELL).round().astype(int), 0, len(gx) - 1)
    j = np.clip(((c[:, 1] - gy[0]) / C.CELL).round().astype(int), 0, len(gy) - 1)
    np.add.at(dens, (j, i), 1)
    w = np.clip(nd.gaussian_filter(dens, 6) * 60, 0, 1)
    z = low * w + soft * (1 - w)
    t = Terrain(z, i0, j0)
    t.z = z - float(t.height(0, 0))
    return t
