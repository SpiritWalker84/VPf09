"""Сессии пользователей: роль, история, флаги режимов (например ожидание промпта видео)."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.services.message_history import MessageHistory


@dataclass(slots=True)
class UserSession:
    """Состояние одного чата Telegram."""

    role_id: str
    history: MessageHistory = field(repr=False)
    awaiting_video_prompt: bool = False
    # Выбранная модель для images.generate; следующее текстовое сообщение — промпт
    pending_image_model: str | None = None


class SessionManager:
    """Потокобезопасность в aiogram обеспечивается однопоточным event loop для обработчиков."""

    def __init__(self, max_history: int, default_role_id: str) -> None:
        self._max_history = max_history
        self._default_role_id = default_role_id
        self._sessions: dict[int, UserSession] = {}

    def get(self, chat_id: int) -> UserSession:
        if chat_id not in self._sessions:
            self._sessions[chat_id] = UserSession(
                role_id=self._default_role_id,
                history=MessageHistory(max_messages=self._max_history),
            )
        return self._sessions[chat_id]

    def set_role(self, chat_id: int, role_id: str) -> None:
        self.get(chat_id).role_id = role_id

    def reset(self, chat_id: int) -> None:
        if chat_id in self._sessions:
            del self._sessions[chat_id]
