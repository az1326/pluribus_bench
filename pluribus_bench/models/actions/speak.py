"""Speak action for public communication."""

from dataclasses import dataclass
from typing import Any

from .base import BaseAction


@dataclass
class SpeakAction(BaseAction):
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": "speak",
            "action_idx": self.action_idx,
            "parameters": {
                "rationale": self.rationale,
                "message": self.message,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SpeakAction":
        return cls(
            action_idx=int(data["action_idx"]),
            rationale=str(data.get("rationale", "")),
            message=str(data["message"]),
        )
