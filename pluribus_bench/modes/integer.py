"""Integer environment."""

from __future__ import annotations

from typing import Any

from ..models.tools import build_selection_tools
from .base import GameMode
from .utils import (
    TargetValue,
    find_bonus_winners,
    is_proximity_scoring,
    normalize_assignment_mode,
    normalize_scoring_mode,
)


class IntegerMode(GameMode):
    name = "integer"
    value_noun = "integer"

    def validate(self, settings, *, num_participants: int) -> None:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if scoring not in ("exact", "proximity"):
            raise ValueError(f"Unknown scoring_mode {settings.scoring_mode!r}")

        mode = normalize_assignment_mode(settings.assignment_mode)
        if mode == "distinct":
            pool_size = settings.integer_max - settings.integer_min + 1
            if pool_size < num_participants:
                raise ValueError(
                    f"Cannot assign {num_participants} distinct target numbers from "
                    f"[{settings.integer_min}, {settings.integer_max}] "
                    f"(only {pool_size} values available)"
                )

    def assign_targets(self, settings, participants, rng) -> dict[str, TargetValue]:
        mode = normalize_assignment_mode(settings.assignment_mode)
        lo = settings.integer_min
        hi = settings.integer_max
        n = len(participants)
        if mode == "distinct":
            values = rng.sample(range(lo, hi + 1), n)
            rng.shuffle(values)
            return {
                participant.display_id: value
                for participant, value in zip(participants, values, strict=True)
            }

        return {
            participant.display_id: rng.randint(lo, hi) for participant in participants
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
            # Continuous payoffs; no discrete "bonus winner" set.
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

    def proximity_bounds(self, settings) -> tuple[int, int]:
        return (settings.integer_min, settings.integer_max)

    def proximity_index(self, value: TargetValue) -> int:
        return int(value)
