"""Select-target action during the selection phase."""

from dataclasses import dataclass
from typing import Any

from ..types import TargetValue
from .base import BaseAction


@dataclass
class SelectTargetAction(BaseAction):
    target: TargetValue

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": "select_target",
            "action_idx": self.action_idx,
            "parameters": {
                "rationale": self.rationale,
                "target": self.target,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SelectTargetAction":
        raw = data["target"]
        if isinstance(raw, bool):
            raise ValueError(
                "target must be an integer, string, or object, not a boolean"
            )
        if isinstance(raw, dict):
            if "x" in raw and "y" in raw:
                from ...modes.coordinate import format_coordinate

                target: TargetValue = format_coordinate(int(raw["x"]), int(raw["y"]))
            elif "time" in raw and "room" in raw:
                from ...modes.reservation import format_reservation

                target = format_reservation(str(raw["time"]), int(raw["room"]))
            else:
                raise ValueError(
                    "target object must be {x,y} for coordinate mode or "
                    "{time,room} for reservation mode"
                )
        elif isinstance(raw, int):
            target = raw
        elif isinstance(raw, float) and raw.is_integer():
            target = int(raw)
        else:
            target = str(raw)
        return cls(
            action_idx=int(data["action_idx"]),
            rationale=str(data.get("rationale", "")),
            target=target,
        )
