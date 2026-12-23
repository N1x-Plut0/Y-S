"""Загрузка исходных данных по области города.

python -m citygen.fetch [слой ...]
"""
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from pyarrow import fs

from . import config as C

BUCKET = "overturemaps-us-west-2"
COORDS = ("xmin", "ymin", "xmax", "ymax")


def row_groups_in_bbox(meta, bbox):
    """Номера row group, чей охват по статистике пересекает bbox."""
    first = meta.row_group(0)
    col = {}
    for i in range(first.num_columns):
        path = first.column(i).path_in_schema
        if path.startswith("bbox."):
            col[path[5:]] = i
    found = []
    for r in range(meta.num_row_groups):
        g = meta.row_group(r)
        st = {k: g.column(col[k]).statistics for k in COORDS}
        if any(s is None or not s.has_min_max for s in st.values()):
            found.append(r)  # без статистики пропускать нельзя
        elif (st["xmin"].min <= bbox[2] and st["xmax"].max >= bbox[0]
              and st["ymin"].min <= bbox[3] and st["ymax"].max >= bbox[1]):
            found.append(r)
    return found


def fetch_layer(name, bbox=C.BBOX, pool_size=48):
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2")
    prefix = f"{BUCKET}/release/{C.OVERTURE_RELEASE}/theme={C.LAYERS[name]}/type={name}/"
    files = [f.path for f in s3.get_file_info(fs.FileSelector(prefix))
             if f.path.endswith(".parquet")]
    if not files:
        raise RuntimeError(f"нет файлов в {prefix}")

    def read(path):
        with s3.open_input_file(path) as fh:
            pf = pq.ParquetFile(fh)
            groups = row_groups_in_bbox(pf.metadata, bbox)
            if not groups:
                return None
            t = pf.read_row_groups(groups)
        b = t["bbox"]
        f = lambda k: pc.struct_field(b, k)
        mask = pc.and_(
            pc.and_(pc.less_equal(f("xmin"), bbox[2]), pc.greater_equal(f("xmax"), bbox[0])),
            pc.and_(pc.less_equal(f("ymin"), bbox[3]), pc.greater_equal(f("ymax"), bbox[1])))
        return t.filter(mask)

    t0 = time.time()
    with ThreadPoolExecutor(pool_size) as ex:
        parts = [t for t in ex.map(read, files) if t is not None]
    if not parts:
        raise RuntimeError(f"{name}: область не найдена ни в одном файле")
    table = pa.concat_tables(parts, promote_options="default")
    C.OVERTURE.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, C.OVERTURE / f"{name}.parquet")
    print(f"{name}: {table.num_rows} объектов, файлов {len(files)}, {time.time()-t0:.0f} с",
          flush=True)


def fetch_dem():
    C.DEM.mkdir(parents=True, exist_ok=True)
    for t in C.DEM_TILES:
        dst = C.DEM / f"{t}.tif"
        if not dst.exists():
            tmp = dst.with_suffix(".part")
            urllib.request.urlretrieve(
                f"https://copernicus-dem-30m.s3.amazonaws.com/{t}/{t}.tif", tmp)
            tmp.rename(dst)
    print("рельеф: готов")


if __name__ == "__main__":
    names = sys.argv[1:] or [*C.LAYERS, "dem"]
    for n in names:
        fetch_dem() if n == "dem" else fetch_layer(n)
