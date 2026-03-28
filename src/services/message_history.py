"""Хранение последних сообщений диалога в формате сообщений Chat Completions API."""

from __future__ import annotations


class MessageHistory:
    """
    Хранит последние реплики для одного чата.

    Формат элементов: {\"role\": \"user\"|\"assistant\", \"content\": str}.
    """

    def __init__(self, max_messages: int = 20) -> None:
        self._messages: list[dict[str, str]] = []
        self._max_messages = max_messages

    def add(self, role: str, content: str) -> None:
        self._messages.append({"role": role, "content": content})
        while len(self._messages) > self._max_messages:
            self._messages.pop(0)

    def as_list(self) -> list[dict[str, str]]:
        """Копия истории для передачи в запрос к модели."""

        return list(self._messages)

    def clear(self) -> None:
        self._messages.clear()
