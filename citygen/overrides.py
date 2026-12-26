"""Исправления отдельных зданий. Только то, что следует из данных или широко известно.

Ключ: начало id здания в Overture. Источник каждой строки: docs/stage2/compare.md.
Поля: style, paint (цвет стен), roof (цвет кровли), pitched, floors, shop.
"""
OVERRIDES = {
    # официальные здания: штукатурка, без случайных витрин
    "cf5ec7db": dict(style="plaster", paint="#ddd5c4", pitched=False, shop=False),  # администрация города
    "a7913cff": dict(style="plaster", paint="#d9d3c6", shop=False),                 # железнодорожный вокзал
    "09cf61c0": dict(style="plaster", paint="#dccba6", shop=False),                 # ДК железнодорожников
    "5ee91d77": dict(style="office", paint="#c9ccce", pitched=False, shop=False),   # Дом связи
    "d41ea282": dict(style="plaster", paint="#a9a397", pitched=False, shop=False),  # художественный музей, бывший банк
    "4673f0cf": dict(style="office", paint="#dcd8d0", pitched=False),               # Сахалинский дом быта
    "5298f4a9": dict(style="plaster", paint="#d8d2c4", shop=False),                 # Сахалинэнерго
    "0d213c53": dict(style="office", paint="#c9ccce", pitched=False),               # торговый центр на площади
    "88c136d1": dict(style="office", paint="#8e979d", pitched=False),
    "b41cd69f": dict(style="office", paint="#c9ccce", pitched=False),
    # медицина и детский сад: в данных нет типа здания, но есть название
    "917e5857": dict(style="plaster", floors=2, shop=False),
    "cbce5c81": dict(style="plaster", shop=False),
    "99f8d786": dict(style="plaster", floors=3, shop=False),
    "4ffc2f8a": dict(style="plaster", paint="#e3c78f", shop=False),
    "b70f46f7": dict(style="plaster", shop=False),
}


def of(id_):
    return OVERRIDES.get(id_[:8], {})
