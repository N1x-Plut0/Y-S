import numpy as np
import pytest
from citygen import config as C, geo

pytestmark = pytest.mark.skipif(not C.OVERTURE.exists(), reason="нет данных: python -m citygen.fetch")


def test_layers_present_and_projected():
    x0, y0, x1, y1 = geo.bounds()
    for name in C.LAYERS:
        props, g = geo.load(name)
        assert len(props) == len(g) > 0
        ids = [p["id"] for p in props]
        assert len(set(ids)) == len(ids), name
        cx = np.median([q.centroid.x for q in g]); cy = np.median([q.centroid.y for q in g])
        assert x0 < cx < x1 and y0 < cy < y1, name


def test_known_distance():
    """Вокзал - краеведческий музей: сверка проекции с геодезическим расстоянием."""
    from pyproj import Geod
    props, g = geo.load("building")
    find = lambda s: next(q.centroid for p, q in zip(props, g)
                          if s in ((p["names"] or {}).get("primary") or ""))
    a, b = find("Железнодорожный вокзал"), find("областной краеведческий музей")
    lon, lat = geo._T.transform([a.x, b.x], [a.y, b.y], direction="INVERSE")
    true = Geod(ellps="WGS84").inv(lon[0], lat[0], lon[1], lat[1])[2]
    assert abs(a.distance(b) - true) < 2


def test_dem():
    z, _ = geo.dem()
    assert np.isfinite(z).all()
    assert 0 <= z.min() < 60 and 500 < z.max() < 1100
