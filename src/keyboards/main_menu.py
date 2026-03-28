"""Reply-меню и inline-кнопки выбора роли."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from src.services.image_models import IMAGE_MODEL_CHOICES
from src.services.prompts_loader import PromptsConfig

# Тексты кнопок постоянного меню (совпадают с обработчиками)
BTN_MODE = "Режим"
BTN_RESET = "Сброс"
BTN_VIDEO = "Видео"
BTN_IMAGE = "Картинка"
BTN_HELP = "Помощь"


def reply_main_menu() -> ReplyKeyboardMarkup:
    """Нижнее меню: быстрый доступ к основным действиям."""

    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_MODE), KeyboardButton(text=BTN_RESET)],
            [KeyboardButton(text=BTN_VIDEO), KeyboardButton(text=BTN_IMAGE)],
            [KeyboardButton(text=BTN_HELP)],
        ],
        resize_keyboard=True,
        input_field_placeholder="Сообщение…",
    )


def inline_image_models_keyboard() -> InlineKeyboardMarkup:
    """Одна кнопка на модель; callback_data: imgm:<model_id>."""

    rows: list[list[InlineKeyboardButton]] = []
    for model_id, label in IMAGE_MODEL_CHOICES:
        rows.append([InlineKeyboardButton(text=label, callback_data=f"imgm:{model_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def inline_roles_keyboard(config: PromptsConfig) -> InlineKeyboardMarkup:
    """Inline-кнопки по списку ролей из конфигурации."""

    rows: list[list[InlineKeyboardButton]] = []
    for role in config.roles:
        rows.append(
            [InlineKeyboardButton(text=role.title, callback_data=f"role:{role.id}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def roles_list_text(config: PromptsConfig) -> str:
    """Текст справки по ролям для /mode и кнопки «Режим»."""

    lines = ["Выберите роль кнопкой ниже или командой /mode:"]
    for r in config.roles:
        lines.append(f"• <b>{r.title}</b> — {r.description}")
    return "\n".join(lines)
