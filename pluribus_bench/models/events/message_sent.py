"""Message sent to public channel."""

from dataclasses import dataclass
from typing import Any

from .base import BaseEvent


@dataclass
class MessageSentEvent(BaseEvent):
    sender: str
    message: str
    rationale: str
    prompt_timestamp: str
    # Exclusive end index into the return-ordered channel at composition time.
    # ``channel[:latest_visible_message]`` is what the speaker could see.
    # None if not recorded.
    latest_visible_message: int | None = None

    def format_for_agent(self, agent_id: str) -> str:
        sender = self._add_you_suffix(self.sender, agent_id)
        text = f"{self._timestamp_prefix()}{sender}: {self.message}"
        if self.sender == agent_id and self.rationale:
            text += f" [your rationale: {self.rationale}]"
        return text

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "message_sent",
            **self.base_fields_to_dict(),
            "sender": self.sender,
            "message": self.message,
            "rationale": self.rationale,
            "prompt_timestamp": self.prompt_timestamp,
            "latest_visible_message": self.latest_visible_message,
        }
