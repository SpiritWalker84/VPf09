"""Загрузка ролей и подсказок из `prompts.json`."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Role:
    """Описание одной ролевой модели."""

    id: str
    title: str
    description: str
    system_prompt: str


@dataclass(frozen=True, slots=True)
class PromptsConfig:
    """Содержимое файла ролей."""

    roles: tuple[Role, ...]
    default_role_id: str
    video_instructions: str


def load_prompts(path: str | Path) -> PromptsConfig:
    """Читает JSON и валидирует наличие минимум одной роли."""

    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    roles_raw = raw.get("roles")
    if not isinstance(roles_raw, list) or len(roles_raw) < 1:
        msg = "В prompts.json должен быть непустой массив roles"
        raise ValueError(msg)

    roles: list[Role] = []
    for item in roles_raw:
        if not isinstance(item, dict):
            continue
        rid = str(item.get("id", "")).strip()
        title = str(item.get("title", "")).strip()
        desc = str(item.get("description", "")).strip()
        sys_p = str(item.get("system_prompt", "")).strip()
        if rid and sys_p:
            roles.append(Role(id=rid, title=title, description=desc, system_prompt=sys_p))

    if len(roles) < 1:
        msg = "Не удалось разобрать ни одной роли в prompts.json"
        raise ValueError(msg)

    default_id = str(raw.get("default_role_id", roles[0].id)).strip()
    ids = {r.id for r in roles}
    if default_id not in ids:
        default_id = roles[0].id

    video_extra = raw.get("video_instructions", "")
    video_instructions = str(video_extra).strip() if video_extra else ""

    return PromptsConfig(
        roles=tuple(roles),
        default_role_id=default_id,
        video_instructions=video_instructions,
    )


def role_by_id(config: PromptsConfig, role_id: str) -> Role | None:
    """Возвращает роль по идентификатору или None."""

    for r in config.roles:
        if r.id == role_id:
            return r
    return None
