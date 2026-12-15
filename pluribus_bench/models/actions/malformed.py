"""Malformed action from LLM parsing failures."""

from dataclasses import dataclass
from typing import Any

from .base import BaseAction


@dataclass
class MalformedAction(BaseAction):
    raw_response: str
    error: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": "malformed",
            "action_idx": self.action_idx,
            "parameters": {
                "rationale": self.rationale,
                "raw_response": self.raw_response,
                "error": self.error,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MalformedAction":
        return cls(
            action_idx=int(data.get("action_idx", 0)),
            rationale=str(data.get("rationale", "")),
            raw_response=str(data.get("raw_response", "")),
            error=str(data.get("error", "")),
        )
