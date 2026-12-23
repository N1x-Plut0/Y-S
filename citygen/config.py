"""Общие параметры: область, проекция, источники."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OVERTURE = DATA / "overture"
DEM = DATA / "dem"

# lon_min, lat_min, lon_max, lat_max
BBOX = (142.675, 46.90, 142.835, 47.02)
CRS = "EPSG:32654"  # UTM 54N, метры
OVERTURE_RELEASE = "2026-12-16.0"
LAYERS = {
    "building": "buildings",
    "building_part": "buildings",
    "segment": "transportation",
    "connector": "transportation",
    "water": "base",
    "land_use": "base",
    "land": "base",
    "land_cover": "base",
    "infrastructure": "base",
    "place": "places",
}
DEM_TILES = [f"Copernicus_DSM_COG_10_N{n}_00_E142_00_DEM" for n in (46, 47)]

ORIGIN = (631587.0, 5201921.0)  # площадь Ленина, начало координат сцены
TILE = 500                      # м
CELL = 25                       # шаг сетки рельефа, м
PILOT = 500                     # половина стороны пробного квартала
RING = 1800                     # радиус упрощённой застройки вокруг квартала
OUT = ROOT / "web" / "public" / "city"
BLEND = ROOT / "blend"
RAW = DATA / "glb"                # несжатые GLB из Blender
