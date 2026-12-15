"""System-prompt template loading and rendering."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..modes.registry import get_mode
from .user_prompt import (
    COMMUNICATION_CHANNEL_RULE_ASYNC,
    COMMUNICATION_CHANNEL_RULE_SYNC,
)

if TYPE_CHECKING:
    from ..models.game_settings import GameSettings
    from ..modes.base import GameMode


def bonus_amount_phrase(multiplier: float) -> str:
    """Wording for the exact-mode bonus line (default 1 → 'point')."""
    if abs(float(multiplier) - 1.0) < 1e-12:
        return "point"
    if float(multiplier).is_integer():
        n = int(multiplier)
        return f"{n} point" if n == 1 else f"{n} points"
    return f"{multiplier:g} points"


def proximity_score_max_phrase(multiplier: float) -> str:
    """Upper end of the proximity score band: ``1 + multiplier`` (default → '2')."""
    top = 1.0 + float(multiplier)
    if abs(top - round(top)) < 1e-12:
        return str(int(round(top)))
    return f"{top:g}"


def load_system_overlay(path: str | Path | None) -> dict[str, Any]:
    """Load an optional JSON overlay (``system_template`` path + ``vars``)."""
    if path is None or not str(path).strip():
        return {}
    config_path = Path(path)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("System prompt overlay must be a JSON object")
    return data


def resolve_system_template_path(
    mode: GameMode,
    overlay: Mapping[str, Any],
    *,
    overlay_path: str | Path | None = None,
) -> Path:
    raw = overlay.get("system_template")
    if raw is None or not str(raw).strip():
        return mode.default_system_template_path()

    template_path = Path(str(raw))
    if template_path.is_absolute():
        return template_path
    if overlay_path is not None:
        candidate = Path(overlay_path).resolve().parent / template_path
        if candidate.is_file():
            return candidate
    cwd_candidate = Path.cwd() / template_path
    if cwd_candidate.is_file():
        return cwd_candidate
    return template_path


def resolve_system_template_path_for_settings(
    game_settings: GameSettings,
    mode: GameMode | None = None,
) -> Path:
    """Return the system prompt template file used for these settings."""
    resolved_mode = mode or get_mode(game_settings.game_mode)
    overlay = load_system_overlay(game_settings.system_overlay)
    return resolve_system_template_path(
        resolved_mode,
        overlay,
        overlay_path=game_settings.system_overlay,
    )


def build_system_prompt(
    *,
    game_settings: GameSettings,
    mode: GameMode | None = None,
) -> str:
    """
    Render the system prompt with mode/overlay vars filled.

    Leaves ``{agent_name}`` and ``{num_participants}`` for runtime formatting.
    """
    resolved_mode = mode or get_mode(game_settings.game_mode)
    overlay = load_system_overlay(game_settings.system_overlay)
    template_path = resolve_system_template_path_for_settings(
        game_settings, mode=resolved_mode
    )
    if not template_path.is_file():
        raise FileNotFoundError(f"System prompt template not found: {template_path}")

    template = template_path.read_text(encoding="utf-8")
    # Mode supplies target_type; overlay vars may add or override keys.
    protocol = getattr(game_settings, "communication_protocol", "async")
    channel_rule = (
        COMMUNICATION_CHANNEL_RULE_SYNC
        if protocol == "sync_rounds"
        else COMMUNICATION_CHANNEL_RULE_ASYNC
    )

    bonus_mult = float(getattr(game_settings, "bonus_multiplier", 1.0))
    vars_map: dict[str, str] = {
        "target_type": resolved_mode.value_noun,
        "communication_channel_rule": channel_rule,
        "bonus_amount": bonus_amount_phrase(bonus_mult),
        "proximity_score_max": proximity_score_max_phrase(bonus_mult),
    }
    if game_settings.game_mode in ("integer", "coordinate"):
        vars_map["integer_min"] = str(game_settings.integer_min)
        vars_map["integer_max"] = str(game_settings.integer_max)
    overlays = overlay.get("vars") or {}
    if not isinstance(overlays, dict):
        raise ValueError("System prompt overlay 'vars' must be an object")
    for key, value in overlays.items():
        vars_map[str(key)] = str(value)

    class _FormatDict(dict):
        def __missing__(self, key: str) -> str:
            return "{" + key + "}"

    return template.format_map(_FormatDict(vars_map))
