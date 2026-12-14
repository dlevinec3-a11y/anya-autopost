"""Продлевает долгоживущий токен Instagram (живёт 60 дней).

Meta обычно возвращает ту же строку с продлённым сроком. Если строка
изменилась, скрипт падает с ошибкой: тогда новый токен нужно положить
в секрет IG_TOKEN вручную (сам токен в лог не печатается).
"""
import hashlib
import os

import requests

old = os.environ["IG_TOKEN"]
if not old.startswith("IG"):
    raise SystemExit(0) if print("Ключ системного пользователя бессрочный, продлевать не нужно.") is None else None
r = requests.get("https://graph.instagram.com/refresh_access_token",
                 params={"grant_type": "ig_refresh_token", "access_token": old}, timeout=60).json()
if "access_token" not in r:
    raise SystemExit(f"Не удалось продлить токен: {r}")
days = r.get("expires_in", 0) // 86400
if r["access_token"] != old:
    raise SystemExit(f"Токен продлён на {days} дн., но строка изменилась "
                     f"(sha {hashlib.sha256(r['access_token'].encode()).hexdigest()[:8]}). Обнови секрет IG_TOKEN.")
print(f"Токен продлён, действует ещё {days} дн.")
