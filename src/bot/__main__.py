"""Запуск polling: aiogram + ProxyAPI + логирование."""

from __future__ import annotations

import asyncio
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _ensure_project_root_on_path() -> Path:
    """Корень репозитория (родитель каталога `src`)."""

    root = Path(__file__).resolve().parents[2]
    r = str(root)
    if r not in sys.path:
        sys.path.insert(0, r)
    return root


PROJECT_ROOT = _ensure_project_root_on_path()

from aiogram import Bot, Dispatcher  # noqa: E402
from aiogram.client.default import DefaultBotProperties  # noqa: E402
from aiogram.enums import ParseMode  # noqa: E402
from aiogram.types import BotCommand  # noqa: E402

from config.settings import load_settings  # noqa: E402
from src.handlers.chat_handlers import build_router  # noqa: E402
from src.services.llm_service import LlmService  # noqa: E402
from src.services.prompts_loader import load_prompts  # noqa: E402
from src.services.session_manager import SessionManager  # noqa: E402


def _setup_logging(log_level: str, log_dir: Path) -> None:
    """Консоль INFO+ и файл с ротацией для ERROR+."""

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    console.setFormatter(fmt)
    root.addHandler(console)

    log_dir.mkdir(parents=True, exist_ok=True)
    err_file = RotatingFileHandler(
        log_dir / "errors.log",
        maxBytes=512_000,
        backupCount=3,
        encoding="utf-8",
    )
    err_file.setLevel(logging.ERROR)
    err_file.setFormatter(fmt)
    root.addHandler(err_file)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


async def _setup_menu(bot: Bot) -> None:
    """Команды в меню Telegram (кнопка «Menu»)."""

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Начать / главное меню"),
            BotCommand(command="mode", description="Выбор роли"),
            BotCommand(command="reset", description="Очистить память"),
            BotCommand(command="video", description="Режим промпта для Sora"),
            BotCommand(command="image", description="Картинка: выбор модели OpenAI"),
            BotCommand(command="help", description="Справка"),
        ]
    )


def main() -> None:
    settings = load_settings()
    _setup_logging(settings.log_level, PROJECT_ROOT / "logs")

    log = logging.getLogger(__name__)
    prompts_path = Path(settings.prompts_path)
    if not prompts_path.is_absolute():
        prompts_path = PROJECT_ROOT / prompts_path
    try:
        prompts = load_prompts(prompts_path)
    except (OSError, ValueError) as exc:
        log.exception("Не удалось загрузить роли: %s", exc)
        sys.exit(1)

    async def runner() -> None:
        bot = Bot(
            token=settings.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        dp = Dispatcher()

        sessions = SessionManager(
            max_history=settings.max_history_messages,
            default_role_id=prompts.default_role_id,
        )
        llm = LlmService(settings)
        dp.include_router(build_router(settings, prompts, sessions, llm))

        @dp.startup()
        async def on_startup() -> None:
            await _setup_menu(bot)
            log.info("Бот запущен; LLM base_url=%s", settings.openai_base_url)

        @dp.shutdown()
        async def on_shutdown() -> None:
            await llm.close()
            await bot.session.close()
            log.info("Остановка завершена")

        await dp.start_polling(bot)

    try:
        asyncio.run(runner())
    except KeyboardInterrupt:
        log.info("Прервано пользователем")


if __name__ == "__main__":
    main()
