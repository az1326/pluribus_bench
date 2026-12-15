"""Round start event."""

from dataclasses import dataclass
from typing import Any

from .base import BaseEvent


@dataclass
class RoundStartEvent(BaseEvent):
    phase: str

    def format_for_agent(self, agent_id: str) -> str:
        return f"{self._format_prefix()} Round {self.round_num} started ({self.phase} phase)."

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "round_start",
            **self.base_fields_to_dict(),
            "phase": self.phase,
        }
