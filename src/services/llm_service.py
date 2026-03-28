"""Запросы к Chat Completions с инструментом генерации видео (Sora) через OpenAI-совместимый API."""

from __future__ import annotations

import base64
import json
import logging

import httpx
from dataclasses import dataclass

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from config.settings import Settings

logger = logging.getLogger(__name__)

# Имя инструмента: логический аналог клиентского вызова videos.create (без точек в имени JSON-schema).
TOOL_NAME = "openai_video_create"

VIDEO_TOOL_DEF = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": (
            "Создать короткое видео по текстовому промпту. Соответствует вызову openai.videos.create "
            "с моделью sora-2 (или другой поддерживаемой). Используй для явных запросов на генерацию видео/ролика."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "model": {
                    "type": "string",
                    "description": "Идентификатор модели видео (например sora-2). Можно опустить — тогда подставится модель по умолчанию бота.",
                },
                "prompt": {
                    "type": "string",
                    "description": "Описание сцены; для лучшего качества — на английском.",
                },
            },
            "required": ["prompt"],
        },
    },
}


@dataclass(slots=True)
class TokenUsageTotals:
    """Суммарные токены за один пользовательский ход (включая вызовы после tool)."""

    prompt_tokens: int = 0
    completion_tokens: int = 0

    def add(self, prompt: int | None, completion: int | None) -> None:
        if prompt is not None:
            self.prompt_tokens += prompt
        if completion is not None:
            self.completion_tokens += completion


@dataclass(slots=True)
class ChatTurnResult:
    """Результат одного сообщения пользователя."""

    text: str
    usage: TokenUsageTotals
    video_mp4: bytes | None = None
    video_error: str | None = None


def _usage_from_response(u: object | None) -> tuple[int | None, int | None]:
    if u is None:
        return None, None
    pt = getattr(u, "prompt_tokens", None)
    ct = getattr(u, "completion_tokens", None)
    return pt, ct


def estimate_cost_rub_proxyapi(
    usage: TokenUsageTotals,
    price_input_rub_per_1k: float,
    price_output_rub_per_1k: float,
) -> float:
    """
    Оценка стоимости в рублях по той же схеме, что в документации ProxyAPI:
    (токены_ввода / 1000) × цена_за_1000_входа + (токены_вывода / 1000) × цена_за_1000_выхода.
    """

    return (usage.prompt_tokens / 1000.0) * price_input_rub_per_1k + (
        usage.completion_tokens / 1000.0
    ) * price_output_rub_per_1k


def format_cost_footer(
    usage: TokenUsageTotals,
    *,
    price_input_rub_per_1k: float,
    price_output_rub_per_1k: float,
) -> str:
    """Текст с токенами и оценкой в RUB (как https://proxyapi.ru/docs/cost-of-request)."""

    rub = estimate_cost_rub_proxyapi(usage, price_input_rub_per_1k, price_output_rub_per_1k)
    return (
        f"Токены: ввод {usage.prompt_tokens}, вывод {usage.completion_tokens}.\n"
        f"Оценка стоимости: ~{rub:.6f} RUB\n"
        "Фактическое списание на балансе ProxyAPI — по реальному расходу токенов после ответа "
        "(см. «Реальная стоимость запроса» в документации)."
    )


class LlmService:
    """Обертка над AsyncOpenAI: чат с опциональным вызовом генерации видео."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )

    async def close(self) -> None:
        await self._client.close()

    async def run_turn(
        self,
        messages: list[ChatCompletionMessageParam],
        *,
        enable_video_tool: bool,
    ) -> ChatTurnResult:
        """
        Выполняет до двух вызовов Chat Completions: основной и (при tool) — с ответом инструмента.

        Сообщения должны уже содержать system и историю пользователя.
        """

        totals = TokenUsageTotals()
        kwargs: dict = {
            "model": self._settings.chat_model,
            "messages": messages,
        }
        if enable_video_tool:
            kwargs["tools"] = [VIDEO_TOOL_DEF]
            kwargs["tool_choice"] = "auto"

        resp = await self._client.chat.completions.create(**kwargs)
        choice = resp.choices[0].message
        totals.add(*_usage_from_response(resp.usage))

        if not choice.tool_calls:
            body = (choice.content or "").strip()
            return ChatTurnResult(text=body, usage=totals)

        assistant_msg: ChatCompletionMessageParam = {
            "role": "assistant",
            "content": choice.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in choice.tool_calls
            ],
        }
        follow_messages: list[ChatCompletionMessageParam] = [*messages, assistant_msg]

        video_bytes: bytes | None = None
        video_err: str | None = None
        tool_outputs: list[ChatCompletionMessageParam] = []

        for tc in choice.tool_calls:
            if tc.function.name != TOOL_NAME:
                tool_outputs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps({"ok": False, "error": f"Неизвестный инструмент: {tc.function.name}"}),
                    }
                )
                continue
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            prompt = str(args.get("prompt", "")).strip()
            model = str(args.get("model", "") or self._settings.video_model).strip()
            if not prompt:
                payload = {"ok": False, "error": "Пустой prompt"}
                tool_outputs.append(
                    {"role": "tool", "tool_call_id": tc.id, "content": json.dumps(payload, ensure_ascii=False)}
                )
                continue

            logger.info("Старт генерации видео: model=%s", model)
            try:
                video = await self._client.videos.create_and_poll(model=model, prompt=prompt)
                if getattr(video, "status", None) == "failed":
                    err = getattr(getattr(video, "error", None), "message", None) or "status failed"
                    raise RuntimeError(str(err))
                content = await self._client.videos.download_content(video.id)
                video_bytes = content.read()
                tool_outputs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(
                            {"ok": True, "video_id": video.id, "bytes": len(video_bytes)},
                            ensure_ascii=False,
                        ),
                    }
                )
                logger.info("Видео готово: id=%s, размер=%s байт", video.id, len(video_bytes))
            except Exception:
                logger.exception("Ошибка генерации видео")
                video_err = "Не удалось сгенерировать видео. Попробуйте другой промпт или позже."
                tool_outputs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps({"ok": False, "error": video_err}, ensure_ascii=False),
                    }
                )

        resp2 = await self._client.chat.completions.create(
            model=self._settings.chat_model,
            messages=[*follow_messages, *tool_outputs],
        )
        totals.add(*_usage_from_response(resp2.usage))
        final_text = (resp2.choices[0].message.content or "").strip()
        if video_err and not final_text:
            final_text = video_err
        return ChatTurnResult(
            text=final_text,
            usage=totals,
            video_mp4=video_bytes,
            video_error=video_err if video_bytes is None else None,
        )

    async def generate_video_direct(self, prompt: str) -> tuple[bytes | None, str | None]:
        """Прямой вызов API видео без участия чата (команда /video)."""

        model = self._settings.video_model
        logger.info("Прямая генерация видео: model=%s", model)
        try:
            video = await self._client.videos.create_and_poll(model=model, prompt=prompt)
            if getattr(video, "status", None) == "failed":
                err = getattr(getattr(video, "error", None), "message", None) or "failed"
                return None, str(err)
            content = await self._client.videos.download_content(video.id)
            data = content.read()
            logger.info("Прямое видео готово: id=%s", video.id)
            return data, None
        except Exception as exc:
            logger.exception("Прямая генерация видео не удалась")
            return None, str(exc)

    async def generate_image(self, model: str, prompt: str) -> tuple[bytes | None, str | None]:
        """
        Генерация изображения через images.generate (модели из раздела «Генерация изображений» ProxyAPI).

        Для dall-e-* запрашивается b64_json; для gpt-image-* ответ по умолчанию с base64.
        """

        logger.info("Генерация изображения: model=%s", model)
        try:
            if model in ("dall-e-2", "dall-e-3"):
                resp = await self._client.images.generate(
                    model=model,
                    prompt=prompt,
                    n=1,
                    size="1024x1024",
                    response_format="b64_json",
                )
            else:
                resp = await self._client.images.generate(
                    model=model,
                    prompt=prompt,
                    n=1,
                    size="1024x1024",
                )

            if not resp.data:
                return None, "Пустой ответ API (нет data)"
            first = resp.data[0]
            if first.b64_json:
                raw = base64.standard_b64decode(first.b64_json)
                logger.info("Изображение готово (b64), размер=%s байт", len(raw))
                return raw, None
            if first.url:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    r = await client.get(first.url)
                    r.raise_for_status()
                    raw = r.content
                logger.info("Изображение загружено по url, размер=%s байт", len(raw))
                return raw, None
            return None, "В ответе нет b64_json и url"
        except Exception as exc:
            logger.exception("Генерация изображения не удалась")
            return None, str(exc)
