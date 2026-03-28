"""Загрузка настроек из переменных окружения и `.env` (секреты не в коде)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True, slots=True)
class Settings:
    """Параметры бота и интеграций."""

    bot_token: str
    openai_api_key: str
    openai_base_url: str
    chat_model: str
    video_model: str
    max_history_messages: int
    price_input_rub_per_1k: float
    price_output_rub_per_1k: float
    log_level: str
    prompts_path: str


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        msg = f"Не задана обязательная переменная окружения: {name}"
        raise RuntimeError(msg)
    return value


def load_settings() -> Settings:
    """Читает настройки после load_dotenv()."""

    max_hist_raw = os.getenv("MAX_HISTORY_MESSAGES", "20")
    try:
        max_hist = int(max_hist_raw)
    except ValueError as exc:
        raise RuntimeError("MAX_HISTORY_MESSAGES должно быть целым числом") from exc

    pin_raw = os.getenv("PRICE_INPUT_RUB_PER_1K", "0.72")
    pout_raw = os.getenv("PRICE_OUTPUT_RUB_PER_1K", "2.88")
    try:
        price_in = float(pin_raw)
        price_out = float(pout_raw)
    except ValueError as exc:
        raise RuntimeError("PRICE_*_RUB_PER_1K должны быть числами") from exc

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.proxyapi.ru/openai/v1").strip().rstrip("/")

    return Settings(
        bot_token=_require("BOT_TOKEN"),
        openai_api_key=_require("OPENAI_API_KEY"),
        openai_base_url=base_url,
        chat_model=os.getenv("CHAT_MODEL", "gpt-4o-mini").strip(),
        video_model=os.getenv("VIDEO_MODEL", "sora-2").strip(),
        max_history_messages=max_hist,
        price_input_rub_per_1k=price_in,
        price_output_rub_per_1k=price_out,
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        prompts_path=os.getenv("PROMPTS_PATH", "prompts.json").strip(),
    )
