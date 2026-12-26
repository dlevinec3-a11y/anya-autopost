# Поиск треков в музыкальной библиотеке Instagram API (только чтение, ничего не публикует)
import os, requests
from post import GRAPH, IG_USER_ID
tok = os.environ["IG_TOKEN"]
print("account:", requests.get(f"{GRAPH}/{IG_USER_ID}", params={"fields": "username,account_type", "access_token": tok}, timeout=30).json())
for line in [l.strip() for l in open("music_test.txt", encoding="utf-8") if l.strip()]:
    typ, _, q = line.partition(":")
    p = {"audio_type": typ, "user_id": IG_USER_ID, "access_token": tok}
    if q: p["search_query"] = q
    a = requests.get(f"{GRAPH}/ig_audio", params=p, timeout=30).json()
    q = line
    found = (a.get("audio") or a.get("data")) or []
    print(f"=== {q}: {len(found)}" + ("" if found else f" {a.get('error', '')}"))
    for t in found[:12]:
        print("   ", t.get("audio_id") or t.get("id"), "|", t.get("title"), "|", t.get("display_artist"))
