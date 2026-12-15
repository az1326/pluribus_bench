"""Code environment."""

from __future__ import annotations

import random
import string
from collections.abc import Sequence
from typing import Any

from ..models.tools import build_selection_tools
from .base import GameMode
from .utils import (
    TargetValue,
    find_bonus_winners,
    normalize_assignment_mode,
    normalize_scoring_mode,
)

CODE_LENGTH = 5
_CODE_ALPHABET = string.ascii_lowercase


def _generate_random_code(rng: random.Random) -> str:
    return "".join(rng.choice(_CODE_ALPHABET) for _ in range(CODE_LENGTH))


def assign_random_codes(
    participants: Sequence[Any],
    *,
    distinct: bool,
    rng: random.Random,
) -> dict[str, str]:
    """Assign one random code per participant."""
    used: set[str] = set()
    codes: dict[str, str] = {}
    for participant in participants:
        if distinct:
            for _ in range(10_000):
                code = _generate_random_code(rng)
                if code not in used:
                    used.add(code)
                    codes[participant.display_id] = code
                    break
            else:
                raise ValueError(
                    f"Failed to assign {len(participants)} distinct "
                    f"{CODE_LENGTH}-letter codes"
                )
        else:
            codes[participant.display_id] = _generate_random_code(rng)
    return codes


class CodeMode(GameMode):
    name = "code"
    value_noun = "code"

    def validate(self, settings, *, num_participants: int) -> None:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if scoring == "proximity":
            raise ValueError(
                "proximity scoring is only supported in integer, coordinate, meeting, meeting_two_day, or reservation mode"
            )
        if scoring != "exact":
            raise ValueError(f"Unknown scoring_mode {settings.scoring_mode!r}")

        mode = normalize_assignment_mode(settings.assignment_mode)
        if mode == "distinct" and num_participants > 26**CODE_LENGTH:
            raise ValueError(
                f"Cannot assign distinct {CODE_LENGTH}-letter lowercase codes to "
                f"{num_participants} participants"
            )

    def assign_targets(self, settings, participants, rng) -> dict[str, TargetValue]:
        mode = normalize_assignment_mode(settings.assignment_mode)
        return assign_random_codes(
            list(participants),
            distinct=(mode == "distinct"),
            rng=rng,
        )

    def bonus_winners(
        self,
        settings,
        *,
        targets: dict[str, TargetValue],
        consensus_value: TargetValue,
    ) -> list[str]:
        del settings
        return find_bonus_winners(
            targets=targets,
            consensus_value=consensus_value,
            case_insensitive=True,
        )

    def selection_tools(self, settings) -> list[dict[str, Any]]:
        del settings
        return build_selection_tools(self.name)
