"""Wait action during communication."""

from dataclasses import dataclass
from typing import Any

from .base import BaseAction


@dataclass
class WaitAction(BaseAction):
    duration_seconds: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": "wait",
            "action_idx": self.action_idx,
            "parameters": {
                "rationale": self.rationale,
                "duration_seconds": self.duration_seconds,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WaitAction":
        return cls(
            action_idx=int(data["action_idx"]),
            rationale=str(data.get("rationale", "")),
            duration_seconds=int(data["duration_seconds"]),
        )
