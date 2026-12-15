"""Base event class for all PluribusBench game events."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def current_event_timestamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


@dataclass
class BaseEvent(ABC):
    round_num: int
    timestamp: str | None = field(default=None, compare=False, kw_only=True)

    def base_fields_to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"round_num": self.round_num}
        if self.timestamp is not None:
            result["timestamp"] = self.timestamp
        return result

    def ensure_timestamp(self) -> None:
        if self.timestamp is None:
            self.timestamp = current_event_timestamp()

    def _add_you_suffix(self, agent_name: str, viewing_agent_id: str) -> str:
        if agent_name == viewing_agent_id:
            return f"{agent_name} (you)"
        return agent_name

    def _format_prefix(self) -> str:
        return f"[Round {self.round_num}]"

    def _timestamp_prefix(self) -> str:
        return f"[{self.timestamp}] " if self.timestamp else ""

    @abstractmethod
    def format_for_agent(self, agent_id: str) -> str:
        pass

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        pass
