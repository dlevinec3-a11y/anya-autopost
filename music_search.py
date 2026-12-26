# Поиск треков в музыкальной библиотеке Instagram API (только чтение, ничего не публикует)
import os, requests
from post import GRAPH, IG_USER_ID
tok = os.environ["IG_TOKEN"]
for q in [l.strip() for l in open("music_test.txt", encoding="utf-8") if l.strip()]:
    a = requests.get(f"{GRAPH}/ig_audio", params={"audio_type": "music", "user_id": IG_USER_ID, "search_query": q, "access_token": tok}, timeout=30).json()
    found = (a.get("audio") or a.get("data")) or []
    print(f"=== {q}: {len(found)}" + ("" if found else f" {a.get('error', '')}"))
    for t in found[:6]:
        print("   ", t.get("audio_id") or t.get("id"), "|", t.get("title"), "|", t.get("display_artist"))
