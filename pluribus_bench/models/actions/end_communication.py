"""End communication action."""

from dataclasses import dataclass
from typing import Any

from .base import BaseAction


@dataclass
class EndCommunicationAction(BaseAction):
    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": "end_communication",
            "action_idx": self.action_idx,
            "parameters": {
                "rationale": self.rationale,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EndCommunicationAction":
        return cls(
            action_idx=int(data["action_idx"]),
            rationale=str(data.get("rationale", "")),
        )
