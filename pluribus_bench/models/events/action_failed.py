"""Failed action event."""

from dataclasses import dataclass
from typing import Any

from .base import BaseEvent


@dataclass
class ActionFailedEvent(BaseEvent):
    agent: str
    action_type: str
    error_message: str
    raw_action: dict[str, Any]

    def format_for_agent(self, agent_id: str) -> str:
        if self.agent != agent_id:
            return ""
        return (
            f"{self._format_prefix()} Your {self.action_type} action failed: "
            f"{self.error_message}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "action_failed",
            **self.base_fields_to_dict(),
            "agent": self.agent,
            "action_type": self.action_type,
            "error_message": self.error_message,
            "raw_action": self.raw_action,
        }
