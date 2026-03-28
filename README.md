# Telegram-бот + LLM (ProxyAPI)

## Краткое описание

**Что делает.** Бот на **aiogram** ведёт диалог через **OpenAI-совместимый API** ([ProxyAPI](https://proxyapi.ru/docs/overview)): память последних реплик, роли из `prompts.json` (`/mode`), сброс `/reset`, генерация **видео** (Sora, `/video` и tool в чате), **картинок** (`/image` → выбор модели из [списка OpenAI](https://proxyapi.ru/docs/openai-models)). Оценка стоимости чата в **₽ за 1000 токенов** — см. [стоимость запроса ProxyAPI](https://proxyapi.ru/docs/cost-of-request). Секреты в **`.env`**.

**Как запускать.** `cp .env.example .env`, заполнить `BOT_TOKEN` и `OPENAI_API_KEY` (ключ ProxyAPI), затем `docker compose up -d --build`. Логи: `docker compose logs -f bot`.

## Стек

Python **3.12**, **aiogram** 3.x, **OpenAI SDK** (AsyncOpenAI), **httpx**, **python-dotenv**, Docker / Compose.

## Структура

| Путь | Назначение |
|------|------------|
| `src/bot/__main__.py` | Запуск polling |
| `src/handlers/chat_handlers.py` | Команды и сообщения |
| `src/services/llm_service.py` | Чат, видео, изображения |
| `config/settings.py`, `prompts.json` | Конфиг и роли |
| `docker-compose.yml`, `Dockerfile` | Сборка и запуск бота |

## Запуск

```bash
cp .env.example .env
# BOT_TOKEN, OPENAI_API_KEY и при необходимости модели / PRICE_*_RUB_PER_1K

docker compose up -d --build
```

Локально: `python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`, затем `python -m src.bot` из корня репозитория.

## Конфигурация

См. **`.env.example`**.
