"""Resolve PluribusBench game-mode implementations by name."""

from __future__ import annotations

from .base import GameMode
from .code import CodeMode
from .coordinate import CoordinateMode
from .gift import GiftMode
from .integer import IntegerMode
from .meeting import MeetingMode
from .meeting_two_day import MeetingTwoDayMode
from .reservation import ReservationMode

_MODES: dict[str, GameMode] = {
    "integer": IntegerMode(),
    "code": CodeMode(),
    "gift": GiftMode(),
    "meeting": MeetingMode(),
    "meeting_two_day": MeetingTwoDayMode(),
    "coordinate": CoordinateMode(),
    "reservation": ReservationMode(),
}


def get_mode(game_mode: str) -> GameMode:
    try:
        return _MODES[game_mode]
    except KeyError as exc:
        known = ", ".join(sorted(_MODES))
        raise ValueError(
            f"Unknown game_mode {game_mode!r}. Known modes: {known}"
        ) from exc


def known_mode_names() -> tuple[str, ...]:
    return tuple(sorted(_MODES))
