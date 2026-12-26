"""Публикует очередную карусель в Telegram-канал и Instagram.

Очередь: queue.json (дата по Москве -> папка в posts/ и подписи).
Состояние: state.json (что уже опубликовано), коммитится workflow.
Токены только из переменных окружения (GitHub Secrets).
"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).parent
MSK = dt.timezone(dt.timedelta(hours=3))
IG_USER_ID = "17841480895283317"  # @anya.derzhis


def graph_base():
    """Ключ от входа через Instagram (IGAA...) работает на graph.instagram.com,
    ключ от входа через Facebook для компаний (EAA...) на graph.facebook.com."""
    t = os.environ.get("IG_TOKEN", "")
    host = "graph.instagram.com" if t.startswith("IG") else "graph.facebook.com"
    return f"https://{host}/v23.0"


GRAPH = graph_base()


def load(name, default):
    p = ROOT / name
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def save(name, data):
    (ROOT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")


def images(folder, sub):
    d = ROOT / "posts" / folder / sub
    return sorted(p for p in d.iterdir() if p.suffix.lower() in (".jpg", ".jpeg"))


def tg_api(method, token, **kw):
    r = requests.post(f"https://api.telegram.org/bot{token}/{method}", timeout=120, **kw)
    if not r.ok:
        raise RuntimeError(f"Telegram {method}: {r.status_code} {r.text[:300]}")
    return r.json()["result"]


def post_telegram(item):
    """Пост в TG: картинки (если есть) + текст, затем по желанию опрос."""
    token, chat = os.environ["TG_TOKEN"], os.environ.get("TG_CHAT") or "@anya_derzhis"
    text = item.get("text_tg") or item.get("caption_tg", "")
    has_imgs = (ROOT / "posts" / item.get("folder", item["id"]) / "tg").is_dir()
    if not has_imgs:
        if text:  # опрос может идти без текста
            tg_api("sendMessage", token, data={"chat_id": chat, "text": text})
    else:
        _post_tg_images(item, token, chat, text)
    for extra in item.get("extra_tg", []):  # доп. сообщения после поста (например, полный список)
        tg_api("sendMessage", token, data={"chat_id": chat, "text": extra})
    for doc in item.get("extra_tg_doc", []):  # файл после поста (например, PDF)
        path = ROOT / "posts" / item.get("folder", item["id"]) / doc["file"]
        with open(path, "rb") as f:
            tg_api("sendDocument", token, data={"chat_id": chat, "caption": doc.get("caption", "")},
                   files={"document": (path.name, f)})
    if item.get("poll"):
        pl = item["poll"]
        tg_api("sendPoll", token, data={"chat_id": chat, "question": pl["question"],
                                         "options": json.dumps(pl["options"], ensure_ascii=False),
                                         "is_anonymous": "true"})
    print("Telegram: опубликовано")


def _post_tg_images(item, token, chat, text):
    files = images(item.get("folder", item["id"]), "tg")
    media, payload = [], {}
    for i, f in enumerate(files):
        m = {"type": "photo", "media": f"attach://p{i}"}
        if i == 0 and text:
            m["caption"] = text
        media.append(m)
        payload[f"p{i}"] = (f.name, f.read_bytes(), "image/jpeg")
    if len(media) == 1:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto",
                          data={"chat_id": chat, "caption": text},
                          files={"photo": payload["p0"]}, timeout=120)
    else:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMediaGroup",
                          data={"chat_id": chat, "media": json.dumps(media, ensure_ascii=False)},
                          files=payload, timeout=120)
    if not r.ok:
        raise RuntimeError(f"Telegram: {r.status_code} {r.text[:300]}")


def ig_wait(cid, token, tries=30):
    for _ in range(tries):
        s = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code", "access_token": token}, timeout=60).json()
        if s.get("status_code") == "FINISHED":
            return
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram: контейнер {cid} с ошибкой {s}")
        time.sleep(5)
    raise RuntimeError("Instagram: контейнер не обработан вовремя")


def post_instagram(item):
    token = os.environ["IG_TOKEN"]
    base = os.environ["IMG_BASE_URL"].rstrip("/")
    urls = [f"{base}/posts/{item.get('folder', item['id'])}/ig/{f.name}" for f in images(item.get("folder", item["id"]), "ig")]
    reel = item.get("reel")
    if reel:
        # Reels из наших картинок (mp4 лежит в posts/<id>/ig/) + музыка из Audio API
        data = {"media_type": "REELS", "share_to_feed": "true", "caption": item.get("caption_ig", ""),
                "video_url": f"{base}/posts/{item.get('folder', item['id'])}/ig/{reel['video']}",
                "access_token": token, "is_ai_generated": "true"}
        # Кандидаты по порядку: хиты (audio_ids, в т.ч. original_sound с записью хита), audio_id, поиск audio_query; в конце без трека
        cands = [str(x) for x in reel.get("audio_ids", [])] + ([str(reel["audio_id"])] if reel.get("audio_id") else [])
        if reel.get("audio_query"):
            a = requests.get(f"{GRAPH}/ig_audio", params={"audio_type": "music", "user_id": IG_USER_ID,
                             "search_query": reel["audio_query"], "access_token": token}, timeout=30).json()
            found = (a.get("audio") or a.get("data")) or []
            for t in found[:3]:
                print("Трек из библиотеки:", t.get("audio_id") or t.get("id"), t.get("title"), "|", t.get("display_artist"))
            if found:
                cands.append(str(found[0].get("audio_id") or found[0].get("id")))
        cands.append(None)
        cid = None
        for aid in cands:
            if aid:
                data["audio_configuration"] = json.dumps({"audio_id": aid, "audio_volume": 100})
            else:
                data.pop("audio_configuration", None)
                print("Reels без трека")
            c = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data=data, timeout=60).json()
            if "id" not in c:
                print("Трек", aid, "не принят:", c)
                continue
            try:
                ig_wait(c["id"], token, tries=60)
            except RuntimeError as e:
                print("Трек", aid, "не прошёл обработку:", e)
                continue
            cid = c
            print("Музыка:", aid)
            break
        if not cid:
            raise RuntimeError("Instagram Reels: ни один вариант не прошёл")
        r = requests.post(f"{GRAPH}/{IG_USER_ID}/media_publish", data={"creation_id": cid["id"], "access_token": token}, timeout=60).json()
        if "id" not in r:
            raise RuntimeError(f"Instagram публикация: {r}")
        print("Instagram Reels: опубликовано", r["id"])
        return
    if len(urls) == 1:
        cid = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data={"image_url": urls[0], "caption": item.get("caption_ig", ""), "access_token": token, "is_ai_generated": "true"}, timeout=60).json()
    else:
        kids = []
        for u in urls:
            r = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data={"image_url": u, "is_carousel_item": "true", "access_token": token}, timeout=60).json()
            if "id" not in r:
                raise RuntimeError(f"Instagram слайд: {r}")
            kids.append(r["id"])
        for k in kids:
            ig_wait(k, token)
        cid = requests.post(f"{GRAPH}/{IG_USER_ID}/media", data={"media_type": "CAROUSEL", "children": ",".join(kids), "caption": item.get("caption_ig", ""), "access_token": token, "is_ai_generated": "true"}, timeout=60).json()
    if "id" not in cid:
        raise RuntimeError(f"Instagram контейнер: {cid}")
    ig_wait(cid["id"], token)
    r = requests.post(f"{GRAPH}/{IG_USER_ID}/media_publish", data={"creation_id": cid["id"], "access_token": token}, timeout=60).json()
    if "id" not in r:
        raise RuntimeError(f"Instagram публикация: {r}")
    print("Instagram: опубликовано", r["id"])


def check():
    """Проверка без публикации: бот жив и является админом канала."""
    token, chat = os.environ["TG_TOKEN"], os.environ.get("TG_CHAT") or "@anya_derzhis"
    me = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=30).json()
    print("Бот:", me.get("result", {}).get("username"), me.get("ok"))
    m = requests.get(f"https://api.telegram.org/bot{token}/getChatMember",
                     params={"chat_id": chat, "user_id": me["result"]["id"]}, timeout=30).json()
    r = m.get("result", {})
    print("В канале:", r.get("status"), "может публиковать:", r.get("can_post_messages"))
    if r.get("status") != "administrator" or not r.get("can_post_messages"):
        sys.exit(1)
    if os.environ.get("IG_TOKEN"):
        u = requests.get(f"{GRAPH}/{IG_USER_ID}", params={"fields": "username,media_count", "access_token": os.environ["IG_TOKEN"]}, timeout=30).json()
        print("Instagram:", u.get("username") or u)
        lim = requests.get(f"{GRAPH}/{IG_USER_ID}/content_publishing_limit", params={"fields": "quota_usage,config", "access_token": os.environ["IG_TOKEN"]}, timeout=30).json()
        print("Лимит публикаций:", lim)
        # можно ли брать музыку для Reels через Audio API
        for q in ("Last Christmas", ""):
            a = requests.get(f"{GRAPH}/ig_audio", params={"audio_type": "music", "user_id": IG_USER_ID, "search_query": q, "access_token": os.environ["IG_TOKEN"]}, timeout=30).json()
            items = (a.get("audio") or a.get("data")) or []
            print(f"Музыка [{q or 'тренды'}]:", len(items), "треков" if items else a)
            for it in items[:5]:
                print("  ", it)
        if not u.get("username"):
            sys.exit(1)


IG_PER_DAY = 4
IG_GAP_MIN = 120  # минимум минут между постами в Instagram (антиспам)


def main():
    if os.environ.get("POST_ID") == "check":
        check()
        return collect_stats()
    today = dt.datetime.now(MSK).date().isoformat()
    now_hm = dt.datetime.now(MSK).strftime("%H:%M")  # not_before: пост не раньше этого времени МСК
    force = os.environ.get("POST_ID")  # ручной запуск конкретного поста
    queue, state = load("queue.json", []), load("state.json", {})
    errors, posted = [], set()  # не больше одного поста в сеть за запуск (антиспам)
    ig_today = sum(1 for v in state.values() if isinstance(v, dict) and str(v.get("ig", "")).startswith(today))
    ig_times = [dt.datetime.fromisoformat(v["ig"]) for v in state.values() if isinstance(v, dict) and v.get("ig")]
    ig_last = max(ig_times) if ig_times else None
    meta = load("tg_meta.json", None)  # название и описание канала, применяются один раз на версию
    if meta and os.environ.get("TG_TOKEN") and state.get("_tg_meta") != meta["v"]:
        try:
            chat = os.environ.get("TG_CHAT") or "@anya_derzhis"
            if meta.get("title"):
                tg_api("setChatTitle", os.environ["TG_TOKEN"], data={"chat_id": chat, "title": meta["title"]})
            tg_api("setChatDescription", os.environ["TG_TOKEN"], data={"chat_id": chat, "description": meta["description"]})
            state["_tg_meta"] = meta["v"]
        except Exception as e:
            print(f"tg_meta не применено: {e}")  # не валим запуск из-за прав бота
    if os.environ.get("IG_TOKEN"):
        # подсказка для Claude: какие треки находятся для будущих Reels (видно в логе запуска)
        for item in queue:
            rq = (item.get("reel") or {}).get("audio_query")
            if rq and not item["reel"].get("audio_id") and not state.get(item["id"], {}).get("ig"):
                try:
                    a = requests.get(f"{GRAPH}/ig_audio", params={"audio_type": "music", "user_id": IG_USER_ID, "search_query": rq,
                                     "access_token": os.environ["IG_TOKEN"]}, timeout=30).json()
                    for t in ((a.get("audio") or a.get("data")) or [])[:5]:
                        print(f"[музыка {item['id']}] {rq}:", t.get("audio_id") or t.get("id"), t.get("title"), "|", t.get("display_artist"))
                    if not (a.get("audio") or a.get("data")):
                        print(f"[музыка {item['id']}] {rq}: ничего", a)
                except Exception as e:
                    print("поиск музыки:", e)
    for item in queue:
        st = state.setdefault(item["id"], {})
        for net, fn, need in (("tg", post_telegram, "TG_TOKEN"), ("ig", post_instagram, "IG_TOKEN")):
            # своя дата для сети: date_tg / date_ig, иначе общая date
            due = item["id"] == force if force else (item.get(f"date_{net}", item["date"]) <= today
                                                     and now_hm >= item.get("not_before", "00:00"))
            if net == "ig" and not force and (ig_today >= IG_PER_DAY or
                    (ig_last and dt.datetime.now(MSK) - ig_last < dt.timedelta(minutes=IG_GAP_MIN))):
                continue  # Instagram: не больше IG_PER_DAY в сутки и не чаще раза в IG_GAP_MIN минут (антиспам)
            if not due or net in posted or st.get(net) or net not in item.get("where", ["tg", "ig"]) or not os.environ.get(need):
                continue
            try:
                fn(item)
                st[net] = dt.datetime.now(MSK).isoformat(timespec="minutes")
                posted.add(net)
                if net == "ig":
                    ig_today += 1
            except Exception as e:  # продолжаем с другой сетью
                errors.append(f"{item['id']}/{net}: {e}")
    save("state.json", {k: v for k, v in state.items() if v})
    collect_stats()
    if errors:
        print("\n".join(errors))
        sys.exit(1)


def collect_stats():
    """Статистика всех постов Instagram в stats.json (для анализа, что заходит)."""
    token = os.environ.get("IG_TOKEN")
    if not token:
        return
    try:
        media = requests.get(f"{GRAPH}/{IG_USER_ID}/media", params={"fields": "id,caption,timestamp,media_type,like_count,comments_count,permalink", "limit": 50, "access_token": token}, timeout=60).json().get("data", [])
        prof = requests.get(f"{GRAPH}/{IG_USER_ID}", params={"fields": "followers_count,media_count", "access_token": token}, timeout=30).json()
        rows = []
        for m in media:
            ins = {}
            for metric in ("reach", "shares", "saved", "views", "total_interactions"):
                r = requests.get(f"{GRAPH}/{m['id']}/insights", params={"metric": metric, "access_token": token}, timeout=30).json()
                if r.get("data"):
                    ins[metric] = r["data"][0]["values"][0]["value"]
            rows.append({"date": m.get("timestamp"), "type": m.get("media_type"), "likes": m.get("like_count"), "comments": m.get("comments_count"), **ins, "caption": (m.get("caption") or "")[:60], "url": m.get("permalink")})
        stats = load("stats.json", {})
        stats[dt.datetime.now(MSK).date().isoformat()] = {"followers": prof.get("followers_count"), "posts": rows}
        save("stats.json", stats)
        print("Статистика:", prof.get("followers_count"), "подписчиков,", len(rows), "постов")
    except Exception as e:  # статистика не должна ломать публикацию
        print("Статистика не собрана:", e)


if __name__ == "__main__":
    main()
