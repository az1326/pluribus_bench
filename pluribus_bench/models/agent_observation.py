"""Agent-facing snapshots of game state and history."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .events import BaseEvent
from .game_settings import GameSettings
from .game_state import GameState, PublicMessage
from .types import TargetValue


@dataclass(frozen=True)
class AgentObservation:
    settings: GameSettings
    state: GameState
    past_events: list[BaseEvent]
    target: TargetValue


@dataclass(frozen=True)
class CommunicationContext:
    public_messages: list[PublicMessage]
    time_remaining_seconds: float
    messages_sent: int
    messages_remaining: int | None
    communication_ended: bool
    available_tools: list[dict[str, Any]]
    action_idx: int
    prompt_timestamp: str
    failed_attempted_events: list[BaseEvent] = field(default_factory=list)


@dataclass(frozen=True)
class SelectionContext:
    available_tools: list[dict[str, Any]]
    action_idx: int
    prompt_timestamp: str
    integer_min: int | None = None
    integer_max: int | None = None
    failed_attempted_events: list[BaseEvent] = field(default_factory=list)
