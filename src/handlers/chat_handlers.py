"""Команды и текстовые сообщения бота."""

from __future__ import annotations

import logging
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from openai.types.chat import ChatCompletionMessageParam

from config.settings import Settings
from src.keyboards.main_menu import (
    BTN_HELP,
    BTN_IMAGE,
    BTN_MODE,
    BTN_RESET,
    BTN_VIDEO,
    inline_image_models_keyboard,
    inline_roles_keyboard,
    reply_main_menu,
    roles_list_text,
)
from src.services.image_models import ALLOWED_IMAGE_MODEL_IDS, image_models_menu_caption
from src.services.llm_service import LlmService, format_cost_footer
from src.services.prompts_loader import PromptsConfig, role_by_id
from src.services.session_manager import SessionManager

logger = logging.getLogger(__name__)

_MAX_MSG = 3800


async def _send_chat_action(message: Message, action: str) -> None:
    """Индикатор действия в чате (aiogram 3: только через Bot, не через Chat.send_action)."""

    if message.bot is None or message.chat is None:
        return
    await message.bot.send_chat_action(chat_id=message.chat.id, action=action)


def _split(text: str) -> list[str]:
    t = text.strip()
    if not t:
        return ["(пусто)"]
    parts: list[str] = []
    while t:
        parts.append(t[:_MAX_MSG])
        t = t[_MAX_MSG:]
    return parts


def build_router(
    settings: Settings,
    prompts: PromptsConfig,
    sessions: SessionManager,
    llm: LlmService,
) -> Router:
    router = Router()

    @router.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        if message.chat is None:
            return
        await message.answer(
            "Привет! Я бот с памятью и ролями. Напишите сообщение — отвечу через LLM (ProxyAPI).\n\n"
            "Команды: /mode, /reset, /video, /image, /help.\n"
            "Или воспользуйтесь кнопками внизу.",
            reply_markup=reply_main_menu(),
        )

    @router.message(Command("help"))
    async def cmd_help(message: Message) -> None:
        await message.answer(
            "<b>Команды</b>\n"
            "/mode — выбрать роль (Ассистент, Разработчик, Аналитик)\n"
            "/reset — очистить память диалога\n"
            "/video — режим: следующим сообщением отправьте промпт для Sora (лучше на английском)\n"
            "/image — меню выбора модели картинки (как в списке ProxyAPI), затем промпт текстом\n"
            "/help — эта справка\n\n"
            "После ответа бот показывает токены и оценку стоимости в RUB (как в доке ProxyAPI: ₽ за 1000 токенов).",
            reply_markup=reply_main_menu(),
        )

    @router.message(F.text == BTN_HELP)
    async def btn_help(message: Message) -> None:
        await cmd_help(message)

    @router.message(Command("mode"))
    async def cmd_mode(message: Message) -> None:
        await message.answer(
            roles_list_text(prompts),
            reply_markup=inline_roles_keyboard(prompts),
        )

    @router.message(F.text == BTN_MODE)
    async def btn_mode(message: Message) -> None:
        await cmd_mode(message)

    @router.callback_query(F.data.startswith("role:"))
    async def on_role_chosen(query: CallbackQuery) -> None:
        if not query.data or not query.message:
            return
        role_id = query.data.split(":", 1)[1]
        role = role_by_id(prompts, role_id)
        if role is None:
            await query.answer("Неизвестная роль", show_alert=True)
            return
        chat_id = query.message.chat.id
        sessions.set_role(chat_id, role_id)
        await query.answer(f"Роль: {role.title}")
        await query.message.answer(f"Роль переключена на «{role.title}». История сохранена.")

    @router.callback_query(F.data.startswith("imgm:"))
    async def on_image_model_chosen(query: CallbackQuery) -> None:
        if not query.data or not query.message:
            return
        model_id = query.data.split(":", 1)[1].strip()
        if model_id not in ALLOWED_IMAGE_MODEL_IDS:
            await query.answer("Неизвестная модель", show_alert=True)
            return
        chat_id = query.message.chat.id
        sess = sessions.get(chat_id)
        sess.pending_image_model = model_id
        sess.awaiting_video_prompt = False
        await query.answer(model_id)
        await query.message.answer(
            f"Выбрана модель <b>{model_id}</b>. Следующим сообщением отправьте описание изображения."
        )

    @router.message(Command("reset"))
    async def cmd_reset(message: Message) -> None:
        if message.chat is None:
            return
        sessions.reset(message.chat.id)
        default_role = role_by_id(prompts, prompts.default_role_id)
        role_label = default_role.title if default_role else prompts.default_role_id
        await message.answer(
            "Память диалога очищена. При следующем сообщении контекст начнётся заново; "
            f"роль по умолчанию — «{role_label}».",
            reply_markup=reply_main_menu(),
        )

    @router.message(F.text == BTN_RESET)
    async def btn_reset(message: Message) -> None:
        await cmd_reset(message)

    @router.message(Command("video"))
    async def cmd_video(message: Message) -> None:
        if message.chat is None:
            return
        sess = sessions.get(message.chat.id)
        sess.awaiting_video_prompt = True
        sess.pending_image_model = None
        await message.answer(
            "Режим видео: следующим сообщением пришлите описание ролика "
            "(желательно на английском, как для Sora). Генерация может занять несколько минут."
        )

    @router.message(F.text == BTN_VIDEO)
    async def btn_video(message: Message) -> None:
        await cmd_video(message)

    @router.message(Command("image"))
    async def cmd_image(message: Message) -> None:
        if message.chat is None:
            return
        sess = sessions.get(message.chat.id)
        sess.awaiting_video_prompt = False
        sess.pending_image_model = None
        await message.answer(
            image_models_menu_caption(),
            reply_markup=inline_image_models_keyboard(),
        )

    @router.message(F.text == BTN_IMAGE)
    async def btn_image(message: Message) -> None:
        await cmd_image(message)

    @router.message(F.text)
    async def on_user_text(message: Message) -> None:
        if message.chat is None or message.text is None or message.from_user is None:
            return
        chat_id = message.chat.id
        text = message.text.strip()
        if not text:
            return

        sess = sessions.get(chat_id)

        if sess.pending_image_model:
            model_id = sess.pending_image_model
            sess.pending_image_model = None
            await _send_chat_action(message, "upload_photo")
            png, err = await llm.generate_image(model_id, text)
            if png:
                await message.answer_photo(photo=BufferedInputFile(png, filename="generated.png"))
                await message.answer(
                    f"Готово (модель <b>{model_id}</b>). "
                    "Списание — по тарифам ProxyAPI на генерацию изображений."
                )
            else:
                logger.error("Изображение не создано: %s", err)
                await message.answer(f"Ошибка генерации: {err or 'неизвестно'}")
            return

        if sess.awaiting_video_prompt:
            sess.awaiting_video_prompt = False
            await _send_chat_action(message, "record_video")
            data, err = await llm.generate_video_direct(text)
            if data:
                await message.answer_video(video=BufferedInputFile(data, filename="sora.mp4"))
                await message.answer(
                    "Видео сгенерировано. Стоимость этой операции зависит от тарифов ProxyAPI "
                    "(токены чата здесь не расходовались)."
                )
            else:
                logger.error("Видео не создано: %s", err)
                await message.answer(f"Ошибка генерации видео: {err or 'неизвестно'}")
            return

        role = role_by_id(prompts, sess.role_id)
        if role is None:
            sess.role_id = prompts.default_role_id
            role = role_by_id(prompts, sess.role_id)
            assert role is not None

        system_parts = [role.system_prompt]
        if prompts.video_instructions:
            system_parts.append(prompts.video_instructions)
        system_content = "\n\n".join(system_parts)

        openai_messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system_content},
            *[{"role": m["role"], "content": m["content"]} for m in sess.history.as_list()],
            {"role": "user", "content": text},
        ]

        await _send_chat_action(message, "typing")
        try:
            result = await llm.run_turn(openai_messages, enable_video_tool=True)
        except Exception:
            logger.exception("Ошибка LLM для chat_id=%s", chat_id)
            await message.answer("Не удалось получить ответ от модели. Проверьте ключ и доступность API.")
            return

        footer = format_cost_footer(
            result.usage,
            price_input_rub_per_1k=settings.price_input_rub_per_1k,
            price_output_rub_per_1k=settings.price_output_rub_per_1k,
        )

        logger.info(
            "Ответ chat_id=%s: prompt_tokens=%s completion_tokens=%s",
            chat_id,
            result.usage.prompt_tokens,
            result.usage.completion_tokens,
        )

        assist_reply = result.text
        if not assist_reply and result.video_mp4:
            assist_reply = "Сгенерировано видео по запросу."
        sess.history.add("user", text)
        sess.history.add("assistant", assist_reply)

        for chunk in _split(assist_reply):
            await message.answer(chunk)

        if result.video_mp4:
            await message.answer_video(video=BufferedInputFile(result.video_mp4, filename="sora.mp4"))

        await message.answer(f"<pre>{footer}</pre>")

    return router
