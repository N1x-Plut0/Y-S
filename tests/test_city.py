"""Проверки построенного квартала (данные должны быть загружены)."""
import json

import numpy as np
import pytest
import shapely

from citygen import config as C

pytestmark = pytest.mark.skipif(not C.OVERTURE.exists(), reason="нет данных")


@pytest.fixture(scope="module")
def city():
    from citygen import buildings, geo
    from citygen.ground import Ground
    from citygen.terrain import build
    L = {}
    for n in ("building", "building_part", "segment", "infrastructure", "land_use", "land", "water", "place"):
        p, g = geo.load(n)
        L[n] = (p, shapely.transform(g, lambda c: c - np.array(C.ORIGIN)))
    T, area = build(), shapely.box(-500, -500, 500, 500)
    return L, T, area, Ground(L, T, area), buildings.specs(L, T, area)


def test_surfaces_partition(city):
    _, _, area, G, _ = city
    assert abs(sum(g.area for g in G.surf.values()) - area.area) < 5


def test_every_building_present(city):
    from citygen.buildings import MONUMENTS
    L, _, area, _, S = city
    p, g = L["building"]
    want = {q["id"] for q, h in zip(p, g) if area.contains(h.centroid) and not q["is_underground"]
            and h.area > 4 and (q["names"] or {}).get("primary") not in MONUMENTS}
    assert want == {s.id for s in S}


def test_buildings_touch_ground(city):
    _, T, _, _, S = city
    from citygen.buildings import build
    from citygen.mesh import Builder
    low = {}
    for s in S:
        B = Builder()
        build(B, s, False)
        z = np.concatenate([q[0].reshape(-1, 3)[:, 2] for v in B.parts.values() for q in v])
        assert np.isfinite(z).all()
        low[s.id] = min(low.get(s.id, 1e9), z.min() - s.zmin)
        assert s.h < 80
    assert max(low.values()) < 0


def test_tile_seams(city):
    """На общей границе тайлов поверхности имеют одинаковую высоту."""
    from citygen.mesh import Builder
    _, _, _, G, _ = city
    edge = []
    for x0 in (-500, 0):
        B = Builder()
        G.build(B, shapely.box(x0, 0, x0 + 500, 500))
        p = np.concatenate([q[0].reshape(-1, 3) for k, v in B.parts.items()
                            if k in ("grass", "yard", "asphalt", "paving", "plaza", "gravel") for q in v])
        p = p[np.abs(p[:, 0]) < 1e-6]
        edge.append({(round(y, 1), round(z, 2)) for _, y, z in p})
    assert len(edge[0]) > 20
    assert len(edge[0] ^ edge[1]) <= .1 * len(edge[0])


def test_props_outside_buildings(city):
    f = C.OUT / "props.json"
    if not f.exists():
        pytest.skip("город не собран")
    placed = json.loads(f.read_text())
    solid = shapely.union_all([s.poly for s in city[4]])
    for k, v in placed.items():
        pts = shapely.points([o[0] for o in v], [o[1] for o in v]) if v else []
        assert not np.any(shapely.contains(solid, pts)), k


def test_overrides_match_buildings(city):
    """Каждое ручное исправление находит ровно одно здание."""
    from citygen.overrides import OVERRIDES
    ids = {s.id for s in city[4]}
    for k in OVERRIDES:
        assert sum(i.startswith(k) for i in ids) == 1, k


def test_heights_fit_floors(city):
    for s in city[4]:
        if s.p.get("num_floors") and s.min == 0:
            assert s.h > 2.3 * s.p["num_floors"], s.id


def test_site_map(city):
    """Небо у стен закрыто сильнее, чем на площади; трава не растёт в домах."""
    from PIL import Image
    f = C.OUT / "site.webp"
    if not f.exists():
        pytest.skip("город не собран")
    a = np.asarray(Image.open(f)).astype(float) / 255
    at = lambda x, y: a[int((500 - y) * 2), int((x + 500) * 2)]
    assert at(15, 12)[0] > .75
    ring = [at(*c) for s in city[4] if s.h > 12 for c in np.asarray(s.poly.buffer(.8).exterior.coords)[::9]
            if max(abs(c[0]), abs(c[1])) < 499]
    assert np.mean([v[0] for v in ring]) < .72
    assert all(at(p.x, p.y)[2] == 0 for p in (s.poly.representative_point() for s in city[4] if s.min == 0)
               if max(abs(p.x), abs(p.y)) < 499)
