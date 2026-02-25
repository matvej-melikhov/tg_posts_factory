# ML News Bot

Telegram-бот, который мониторит ML-новости из RSS, Nitter (X/Twitter) и Telegram-каналов, выбирает топ-5 самых интересных и генерирует пресеты постов в вашем стиле.

## Быстрый старт

### 1. Настройка

```bash
cp .env.example .env
```

Заполните `.env`:

| Переменная | Описание |
|---|---|
| `BOT_TOKEN` | Токен от @BotFather |
| `OWNER_CHAT_ID` | Ваш Telegram user ID (узнать у @userinfobot) |
| `OPENROUTER_API_KEY` | Ключ с openrouter.ai |
| `TG_API_ID` / `TG_API_HASH` | С my.telegram.org (нужно для чтения каналов) |
| `TG_SESSION_STRING` | Получить запуском `python scripts/get_session.py` |

### 2. Получение Telethon-сессии

```bash
pip install telethon
python scripts/get_session.py
```

Скопируйте строку сессии в `.env` как `TG_SESSION_STRING`.

### 3. Источники

Отредактируйте [config/sources.yaml](config/sources.yaml):

```yaml
rss:
  - name: "Hugging Face Blog"
    url: "https://huggingface.co/blog/feed.xml"

nitter:
  - name: "Karpathy"
    username: "karpathy"

telegram:
  - name: "ML канал"
    username: "ml_channel_username"
```

### 4. Референсы стиля

Вставьте 3–5 примеров ваших постов в [references.md](references.md), разделив их через `---`.

### 5. Запуск

```bash
# Docker (рекомендуется)
docker compose up -d

# Или напрямую
pip install -r requirements.txt
python -m bot.main
```

## Команды бота

| Команда | Описание |
|---|---|
| `/start` | Приветствие |
| `/run` | Запустить сбор прямо сейчас |
| `/status` | Показать текущие настройки |

## Расписание

По умолчанию бот запускается каждые 6 часов. Изменить: `SCHEDULE_HOURS=12` в `.env`.
