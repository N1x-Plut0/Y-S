# Y-S: Южно-Сахалинск для прогулок в браузере

Город строится в Blender по открытым данным. Этап 1 из 9: данные загружены и проверены.

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m citygen.fetch       # исходные данные в data/ (около 80 МБ)
python -m citygen.coverage    # карты покрытия в docs/stage1/
python -m pytest tests
```

Данные: © OpenStreetMap contributors, Overture Maps Foundation (ODbL);
Copernicus DEM © DLR e.V., Airbus Defence and Space GmbH, предоставлено ЕС и ESA.
