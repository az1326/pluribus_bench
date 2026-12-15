"""Unknown action type from LLM."""

from dataclasses import dataclass
from typing import Any

from .base import BaseAction


@dataclass
class UnknownAction(BaseAction):
    action_type: str
    raw_data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": "unknown",
            "action_idx": self.action_idx,
            "parameters": {
                "rationale": self.rationale,
                "action_type": self.action_type,
                "raw_data": self.raw_data,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UnknownAction":
        return cls(
            action_idx=int(data.get("action_idx", 0)),
            rationale=str(data.get("rationale", "")),
            action_type=str(data.get("action_type", "")),
            raw_data=dict(data.get("raw_data", {})),
        )
