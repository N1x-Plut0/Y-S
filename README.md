# Y-S: Южно-Сахалинск для прогулок в браузере

Город строится в Blender по открытым данным. Этап 2 из 9: пробный квартал 1×1 км вокруг площади Ленина, по которому можно ходить.

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m citygen.fetch       # исходные данные в data/ (около 80 МБ)
python -m citygen.coverage    # карты покрытия в docs/stage1/
python -m citygen.textures    # текстуры
python -m citygen.build       # сцена Blender: blend/pilot.blend и GLB
python -m pytest tests

cd web && npm install
npm run pack                  # сжатие и проверка GLB
npm run dev                   # открыть прогулку
npm run build && npm test     # сборка и проверки в Chromium (нужен Playwright)
```

Управление: WASD, Shift бег, пробел прыжок, V смена вида, M меню. На телефоне джойстик и кнопки.

Данные: © OpenStreetMap contributors, Overture Maps Foundation (ODbL);
Copernicus DEM © DLR e.V., Airbus Defence and Space GmbH, предоставлено ЕС и ESA.
