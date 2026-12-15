"""Communication phase ended."""

from dataclasses import dataclass
from typing import Any

from .base import BaseEvent


@dataclass
class CommunicationEndEvent(BaseEvent):
    reason: str
    total_messages: int

    def format_for_agent(self, agent_id: str) -> str:
        return (
            f"{self._timestamp_prefix()}Communication ended ({self.reason}). "
            f"Total messages: {self.total_messages}."
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "communication_end",
            **self.base_fields_to_dict(),
            "reason": self.reason,
            "total_messages": self.total_messages,
        }
