"""Coordinate environment — 2-D integer grid with Manhattan proximity."""

from __future__ import annotations

from typing import Any

from ..models.tools import build_selection_tools
from .base import GameMode
from .utils import (
    TargetValue,
    find_bonus_winners,
    is_proximity_scoring,
    manhattan_proximity_rewards,
    normalize_assignment_mode,
    normalize_scoring_mode,
)


def format_coordinate(x: int, y: int) -> str:
    return f"{x},{y}"


def parse_coordinate(value: TargetValue) -> tuple[int, int]:
    if isinstance(value, dict):
        if "x" not in value or "y" not in value:
            raise ValueError(f"Invalid coordinate object {value!r}")
        return int(value["x"]), int(value["y"])
    text = str(value).strip()
    if "," not in text:
        raise ValueError(f"Invalid coordinate {value!r}; expected 'x,y'")
    left, right = text.split(",", 1)
    return int(left.strip()), int(right.strip())


class CoordinateMode(GameMode):
    """Proximity consensus over integer coordinates in [min, max] × [min, max]."""

    name = "coordinate"
    value_noun = "coordinate"

    def validate(self, settings, *, num_participants: int) -> None:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if scoring not in ("exact", "proximity"):
            raise ValueError(f"Unknown scoring_mode {settings.scoring_mode!r}")

        mode = normalize_assignment_mode(settings.assignment_mode)

        side = settings.integer_max - settings.integer_min + 1
        pool_size = side * side
        if mode == "distinct" and pool_size < num_participants:
            raise ValueError(
                f"Cannot assign {num_participants} distinct coordinates from "
                f"[{settings.integer_min}, {settings.integer_max}]^2 "
                f"(only {pool_size} values available)"
            )

    def assign_targets(self, settings, participants, rng) -> dict[str, TargetValue]:
        mode = normalize_assignment_mode(settings.assignment_mode)

        lo = settings.integer_min
        hi = settings.integer_max
        n = len(participants)
        if mode == "distinct":
            pool = [
                format_coordinate(x, y)
                for x in range(lo, hi + 1)
                for y in range(lo, hi + 1)
            ]
            values = rng.sample(pool, n)
            return {
                participant.display_id: value
                for participant, value in zip(participants, values, strict=True)
            }

        return {
            participant.display_id: format_coordinate(
                rng.randint(lo, hi), rng.randint(lo, hi)
            )
            for participant in participants
        }

    def bonus_winners(
        self,
        settings,
        *,
        targets: dict[str, TargetValue],
        consensus_value: TargetValue,
    ) -> list[str]:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if is_proximity_scoring(scoring):
            return []
        return find_bonus_winners(
            targets=targets,
            consensus_value=consensus_value,
            case_insensitive=False,
        )

    def selection_tools(self, settings) -> list[dict[str, Any]]:
        return build_selection_tools(
            self.name,
            integer_min=settings.integer_min,
            integer_max=settings.integer_max,
        )

    def supports_proximity_scoring(self) -> bool:
        return True

    def _coords(self, value: TargetValue) -> tuple[float, float]:
        x, y = parse_coordinate(value)
        return (float(x), float(y))

    def _max_manhattan(self, settings) -> float:
        side = settings.integer_max - settings.integer_min
        return float(2 * side)

    def compute_proximity_rewards(
        self,
        settings,
        *,
        participant_ids: list[str],
        targets: dict[str, TargetValue],
        consensus_value: TargetValue,
        round_num: int,
        scoring_mode: str,
    ) -> dict[str, float]:
        return manhattan_proximity_rewards(
            participant_ids=participant_ids,
            target_coords={pid: self._coords(value) for pid, value in targets.items()},
            consensus_coords=self._coords(consensus_value),
            max_distance=self._max_manhattan(settings),
            round_num=round_num,
            bonus_multiplier=float(getattr(settings, "bonus_multiplier", 1.0)),
        )
