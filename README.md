# Автопостинг «Аня, держись»

Каждый день в 18:45 МСК GitHub запускает `post.py`: он берёт из `queue.json` посты с датой не позже сегодняшней (по Москве) и публикует их в Telegram-канал и Instagram. Что уже вышло, отмечается в `state.json`, повторно не публикуется.

Новый пост: папка `posts/<id>/tg` (картинки для Telegram) и `posts/<id>/ig` (для Instagram, только JPEG), плюс запись в `queue.json`.

Секреты (Settings → Secrets → Actions): `TG_TOKEN`, `IG_TOKEN`. Ручной запуск: вкладка Actions → «Автопост» → Run workflow.
