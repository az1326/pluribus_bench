"""Game start event."""

from dataclasses import dataclass
from typing import Any

from .base import BaseEvent


@dataclass
class GameStartEvent(BaseEvent):
    participants: list[str]
    integer_min: int | None = None
    integer_max: int | None = None

    def _range_note(self) -> str:
        if self.integer_min is None or self.integer_max is None:
            return ""
        return f" Integers are drawn from [{self.integer_min}, {self.integer_max}]."

    def format_for_agent(self, agent_id: str) -> str:
        return (
            f"{self._format_prefix()} Game started with participants: "
            f"{', '.join(self.participants)}.{self._range_note()}"
        )

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "event_type": "game_start",
            **self.base_fields_to_dict(),
            "participants": self.participants,
        }
        if self.integer_min is not None:
            payload["integer_min"] = self.integer_min
        if self.integer_max is not None:
            payload["integer_max"] = self.integer_max
        return payload
