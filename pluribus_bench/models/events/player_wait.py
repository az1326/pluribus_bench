"""Player chose to wait during communication."""

from dataclasses import dataclass
from typing import Any

from .base import BaseEvent


@dataclass
class PlayerWaitEvent(BaseEvent):
    player: str
    duration_seconds: int
    rationale: str

    def format_for_agent(self, agent_id: str) -> str:
        if self.player != agent_id:
            return ""
        return (
            f"{self._format_prefix()} You chose to wait for "
            f"{self.duration_seconds}s. [rationale: {self.rationale}]"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "player_wait",
            **self.base_fields_to_dict(),
            "player": self.player,
            "duration_seconds": self.duration_seconds,
            "rationale": self.rationale,
        }
