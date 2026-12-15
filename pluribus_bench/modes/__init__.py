"""
Game-mode policies: code, integer, coordinate, gift, meeting,
meeting_two_day, and reservation.

Each mode validates settings, assigns targets, defines selection tools,
and computes bonus winners. Shared helpers (scoring/assignment-mode names,
rewards, message caps) live in ``utils``; registration in ``registry``.
"""

from .base import GameMode
from .registry import get_mode, known_mode_names
from .utils import (
    ASSIGNMENT_MODES,
    SCORING_MODES,
    TargetValue,
    compute_episode_rewards,
    format_max_messages,
    is_proximity_scoring,
    message_cap_reached,
    messages_remaining,
    normalize_assignment_mode,
    normalize_scoring_mode,
    selections_match,
)

__all__ = [
    "ASSIGNMENT_MODES",
    "SCORING_MODES",
    "GameMode",
    "TargetValue",
    "compute_episode_rewards",
    "format_max_messages",
    "get_mode",
    "is_proximity_scoring",
    "known_mode_names",
    "message_cap_reached",
    "messages_remaining",
    "normalize_assignment_mode",
    "normalize_scoring_mode",
    "selections_match",
]
