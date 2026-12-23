"""Чтение слоёв в метрах UTM 54N и рельефа."""
import numpy as np
import pyarrow.parquet as pq
import shapely
from pyproj import Transformer

from . import config as C

_T = Transformer.from_crs(4326, C.CRS, always_xy=True)


def load(name):
    """(список свойств, массив геометрий в UTM)."""
    t = pq.read_table(C.OVERTURE / f"{name}.parquet")
    geom = shapely.from_wkb(t["geometry"].to_pylist())
    geom = shapely.transform(geom, _T.transform, interleaved=False)
    return t.drop_columns(["geometry", "bbox"]).to_pylist(), geom


def bounds():
    """Прямоугольник UTM, охватывающий область."""
    return _T.transform_bounds(*C.BBOX)


def dem(step=30.0):
    """Высоты на сетке UTM: (z, extent), строки с севера на юг."""
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject
    x0, y0, x1, y1 = bounds()
    w, h = int(np.ceil((x1 - x0) / step)), int(np.ceil((y1 - y0) / step))
    out = np.full((h, w), np.nan, "float32")
    dst = from_origin(x0, y1, step, step)
    for t in C.DEM_TILES:
        with rasterio.open(C.DEM / f"{t}.tif") as src:
            part = np.full_like(out, np.nan)
            reproject(rasterio.band(src, 1), part, dst_transform=dst, dst_crs=C.CRS,
                      dst_nodata=np.nan, resampling=Resampling.bilinear)
        out = np.where(np.isnan(out), part, out)
    return out, (x0, x0 + w * step, y1 - h * step, y1)
