"""Dynamic game state snapshot."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class PublicMessage:
    """A message in the public communication channel."""

    sender: str
    content: str
    rationale: str
    timestamp: str
    prompt_timestamp: str
    # Number of channel messages visible when this message was composed
    # (exclusive end index into the return-ordered channel). None if not recorded.
    latest_visible_message: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GameState:
    """Dynamic state visible during play."""

    round_num: int
    phase: str
    participants: list[str]
    is_game_over: bool
    public_messages: list[PublicMessage] = field(default_factory=list)
    communication_time_remaining: float = 0.0
    player_messages_sent: dict[str, int] = field(default_factory=dict)
    player_communication_ended: dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "round_num": self.round_num,
            "phase": self.phase,
            "participants": self.participants,
            "is_game_over": self.is_game_over,
            "public_messages": [m.to_dict() for m in self.public_messages],
            "communication_time_remaining": self.communication_time_remaining,
            "player_messages_sent": self.player_messages_sent,
            "player_communication_ended": self.player_communication_ended,
        }
