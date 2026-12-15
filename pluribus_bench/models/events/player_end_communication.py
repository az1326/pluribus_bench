"""Player ended communication."""

from dataclasses import dataclass
from typing import Any

from .base import BaseEvent


@dataclass
class PlayerEndCommunicationEvent(BaseEvent):
    player: str
    rationale: str

    def format_for_agent(self, agent_id: str) -> str:
        player = self._add_you_suffix(self.player, agent_id)
        text = f"{self._format_prefix()} {player} ended communication."
        if self.player == agent_id and self.rationale:
            text += f" [your rationale: {self.rationale}]"
        return text

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "player_end_communication",
            **self.base_fields_to_dict(),
            "player": self.player,
            "rationale": self.rationale,
        }
