"""Game end event."""

from dataclasses import dataclass
from typing import Any

from ..types import TargetValue
from .base import BaseEvent


@dataclass
class GameEndEvent(BaseEvent):
    consensus_reached: bool
    bonus_winners: list[str]
    reason: str
    consensus_value: TargetValue | None = None
    episode_rewards: dict[str, float] | None = None
    cumulative_rewards: dict[str, float] | None = None

    def _consensus_label(self) -> str:
        return f"Consensus: {self.consensus_value!r}."

    def _bonus_label(self) -> str:
        return "(consensus matched their target)."

    def _format_rewards_block(self) -> list[str]:
        lines: list[str] = []
        if self.episode_rewards:
            ordered = ", ".join(
                f"{pid}={self.episode_rewards[pid]:g}"
                for pid in sorted(self.episode_rewards)
            )
            lines.append(f"Episode rewards: {ordered}")
        if self.cumulative_rewards:
            ordered = ", ".join(
                f"{pid}={self.cumulative_rewards[pid]:g}"
                for pid in sorted(self.cumulative_rewards)
            )
            lines.append(f"Cumulative rewards: {ordered}")
        return lines

    def format_for_agent(self, agent_id: str) -> str:
        lines = [f"{self._format_prefix()} Game ended ({self.reason})."]
        if self.consensus_reached:
            lines.append(self._consensus_label())
            if self.bonus_winners:
                winners = [
                    self._add_you_suffix(w, agent_id) for w in self.bonus_winners
                ]
                lines.append(
                    f"Bonus goal achieved by: {', '.join(winners)} "
                    f"{self._bonus_label()}"
                )
        else:
            lines.append("No consensus was reached.")
        if self.episode_rewards is not None and agent_id in self.episode_rewards:
            lines.append(f"Your episode reward: {self.episode_rewards[agent_id]:g}")
        if self.cumulative_rewards is not None and agent_id in self.cumulative_rewards:
            lines.append(
                f"Your cumulative reward: {self.cumulative_rewards[agent_id]:g}"
            )
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "game_end",
            **self.base_fields_to_dict(),
            "consensus_reached": self.consensus_reached,
            "consensus_value": self.consensus_value,
            "bonus_winners": self.bonus_winners,
            "reason": self.reason,
            "episode_rewards": self.episode_rewards,
            "cumulative_rewards": self.cumulative_rewards,
        }
