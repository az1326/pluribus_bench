"""Round summary after selection phase."""

from dataclasses import dataclass, field
from typing import Any

from ..types import TargetValue
from .base import BaseEvent


def holder_key(value: Any, *, case_insensitive: bool) -> str:
    text = str(value)
    return text.lower() if case_insensitive else text


@dataclass
class RoundSummaryEvent(BaseEvent):
    selections: dict[str, Any]
    consensus_reached: bool
    holders_by_target: dict[str, list[str]] = field(default_factory=dict)
    consensus_value: TargetValue | None = None
    case_insensitive_holders: bool = False

    def _holders_for(self, selection: Any) -> list[str]:
        key = holder_key(selection, case_insensitive=self.case_insensitive_holders)
        return self.holders_by_target.get(key, [])

    def format_for_agent(self, agent_id: str) -> str:
        lines = [f"{self._format_prefix()} Round summary:"]
        for player, selection in sorted(self.selections.items()):
            holder_note = ""
            holders = self._holders_for(selection)
            if holders:
                holder_names = [self._add_you_suffix(h, agent_id) for h in holders]
                holder_note = f" (held by {', '.join(holder_names)})"
            player_label = self._add_you_suffix(player, agent_id)
            lines.append(f"  {player_label} selected {selection!r}{holder_note}")
        if self.consensus_reached:
            lines.append(f"  Consensus reached on {self.consensus_value!r}.")
        else:
            lines.append("  No consensus this round.")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": "round_summary",
            **self.base_fields_to_dict(),
            "selections": self.selections,
            "holders_by_target": {
                str(k): list(v) for k, v in self.holders_by_target.items()
            },
            "consensus_reached": self.consensus_reached,
            "consensus_value": self.consensus_value,
            "case_insensitive_holders": self.case_insensitive_holders,
        }
