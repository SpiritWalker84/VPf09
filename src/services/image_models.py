"""Модели генерации изображений OpenAI через ProxyAPI.

Список синхронизирован с документацией:
https://proxyapi.ru/docs/openai-models (раздел «Генерация изображений»).
"""

from __future__ import annotations

# (идентификатор модели в API, короткая подпись на кнопке)
IMAGE_MODEL_CHOICES: tuple[tuple[str, str], ...] = (
    ("gpt-image-1.5", "gpt-image-1.5"),
    ("gpt-image-1", "gpt-image-1"),
    ("gpt-image-1-mini", "gpt-image-1-mini"),
    ("dall-e-3", "dall-e-3"),
    ("dall-e-2", "dall-e-2"),
)

ALLOWED_IMAGE_MODEL_IDS: frozenset[str] = frozenset(m[0] for m in IMAGE_MODEL_CHOICES)


def image_models_menu_caption() -> str:
    """Текст к меню выбора модели."""

    return (
        "<b>Генерация изображения</b>\n"
        "Выберите модель (как в списке OpenAI на ProxyAPI):\n"
        "• gpt-image-1.5, gpt-image-1, gpt-image-1-mini\n"
        "• dall-e-3, dall-e-2\n\n"
        "После выбора пришлите <b>одним сообщением</b> описание картинки (промпт)."
    )
