"""Selection cast event."""

from dataclasses import dataclass
from typing import Any

from ..types import TargetValue
from .base import BaseEvent


@dataclass
class SelectionCastEvent(BaseEvent):
    player: str
    rationale: str
    target: TargetValue
    value_noun: str = "target"

    def format_for_agent(self, agent_id: str) -> str:
        if self.player == agent_id:
            return (
                f"{self._format_prefix()} You selected {self.target!r}. "
                f"[rationale: {self.rationale}]"
            )
        return f"{self._format_prefix()} {self.player} selected a {self.value_noun}."

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "selection_cast",
            **self.base_fields_to_dict(),
            "player": self.player,
            "rationale": self.rationale,
            "target": self.target,
            "value_noun": self.value_noun,
        }
