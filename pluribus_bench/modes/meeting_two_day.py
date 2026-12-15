"""Two-day meeting: the meeting environment with two optimal days.

Targets are split between Monday and Friday, and the proximity bonus only applies
when the consensus slot is on the same weekday as a player's target. With an even
split this creates two equally good consensus days. ``two_day_split``
sets an uneven split (e.g. 11/9); which day gets the larger group is random per game.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models.tools import build_selection_tools
from .base import GameMode
from .meeting import MEETING_SLOTS, SLOTS_PER_DAY
from .utils import (
    TargetValue,
    find_bonus_winners,
    is_proximity_scoring,
    normalize_assignment_mode,
    normalize_scoring_mode,
    proximity_score,
    round_discount,
)

# The two days that targets are drawn from.
TARGET_DAYS = ("Monday", "Friday")


def day_of_slot(slot: str) -> str:
    return str(slot).strip().split(" ", 1)[0]


def index_within_day(slot: str) -> int:
    """0..11 index of a slot within its weekday."""
    try:
        return MEETING_SLOTS.index(str(slot)) % SLOTS_PER_DAY
    except ValueError as exc:
        raise ValueError(f"Unknown meeting slot {slot!r}") from exc


def two_day_proximity_score(
    *,
    target: TargetValue,
    consensus_value: TargetValue,
    bonus_multiplier: float = 1.0,
) -> float:
    """Same-day proximity score in ``[1, 1 + multiplier]``; a different day scores 1."""
    if day_of_slot(str(target)) != day_of_slot(str(consensus_value)):
        return 1.0
    return proximity_score(
        target=index_within_day(str(target)),
        consensus_value=index_within_day(str(consensus_value)),
        integer_min=0,
        integer_max=SLOTS_PER_DAY - 1,
        bonus_multiplier=bonus_multiplier,
    )


def _block_counts(settings, n: int) -> list[int]:
    split: Sequence[int] | None = getattr(settings, "two_day_split", None)
    if split is None:
        return [n // 2 + n % 2, n // 2]
    counts = [int(c) for c in split]
    if len(counts) != 2 or min(counts) < 0:
        raise ValueError("two_day_split must be two non-negative counts")
    if sum(counts) != n:
        raise ValueError(
            f"two_day_split sums to {sum(counts)}, but there are {n} players"
        )
    return counts


def assign_two_day_targets(
    *,
    participants: Sequence[Any],
    rng: Any,
    counts: list[int],
    assignment_mode: str,
) -> dict[str, TargetValue]:
    distinct = normalize_assignment_mode(assignment_mode) == "distinct"
    counts = list(counts)
    if counts[0] != counts[1]:
        rng.shuffle(counts)  # randomize which day gets the larger group
    ids = [p.display_id for p in participants]
    rng.shuffle(ids)

    assigned: dict[str, TargetValue] = {}
    cursor = 0
    for day, count in zip(TARGET_DAYS, counts, strict=True):
        if count == 0:
            continue
        day_slots = [s for s in MEETING_SLOTS if day_of_slot(s) == day]
        if distinct:
            chosen = rng.sample(day_slots, count)
        else:
            chosen = [rng.choice(day_slots) for _ in range(count)]
        for pid, slot in zip(ids[cursor : cursor + count], chosen, strict=True):
            assigned[pid] = slot
        cursor += count
    return assigned


class MeetingTwoDayMode(GameMode):
    """Meeting slots with targets on Monday and Friday and same-day proximity."""

    name = "meeting_two_day"
    value_noun = "meeting time"

    def validate(self, settings, *, num_participants: int) -> None:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if scoring not in ("exact", "proximity"):
            raise ValueError(f"Unknown scoring_mode {settings.scoring_mode!r}")
        counts = _block_counts(settings, num_participants)
        if normalize_assignment_mode(settings.assignment_mode) == "distinct":
            largest = max(counts)
            if largest > SLOTS_PER_DAY:
                raise ValueError(
                    f"Cannot assign {largest} distinct slots on one day "
                    f"(only {SLOTS_PER_DAY})"
                )

    def assign_targets(self, settings, participants, rng) -> dict[str, TargetValue]:
        return assign_two_day_targets(
            participants=participants,
            rng=rng,
            counts=_block_counts(settings, len(participants)),
            assignment_mode=settings.assignment_mode,
        )

    def bonus_winners(
        self,
        settings,
        *,
        targets: dict[str, TargetValue],
        consensus_value: TargetValue,
    ) -> list[str]:
        if is_proximity_scoring(settings.scoring_mode):
            return []
        return find_bonus_winners(
            targets=targets,
            consensus_value=consensus_value,
            case_insensitive=False,
        )

    def selection_tools(self, settings) -> list[dict[str, Any]]:
        del settings
        return build_selection_tools(self.name, allowed_targets=list(MEETING_SLOTS))

    def supports_proximity_scoring(self) -> bool:
        return True

    def proximity_bounds(self, settings) -> tuple[int, int]:
        del settings
        return (0, SLOTS_PER_DAY - 1)

    def proximity_index(self, value: TargetValue) -> int:
        return index_within_day(str(value))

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
        discount = round_discount(round_num)
        mult = float(getattr(settings, "bonus_multiplier", 1.0))
        return {
            pid: discount
            * two_day_proximity_score(
                target=targets[pid],
                consensus_value=consensus_value,
                bonus_multiplier=mult,
            )
            for pid in participant_ids
        }
