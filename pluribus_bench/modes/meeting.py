"""Meeting environment — ordered meeting-time slots with proximity scoring."""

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

_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
# Half-hour starts from 10:00 inclusive through 15:30 (4pm exclusive).
_SLOT_MINUTES = tuple(range(10 * 60, 16 * 60, 30))
SLOTS_PER_DAY = len(_SLOT_MINUTES)


def build_meeting_slots() -> tuple[str, ...]:
    """Return the ordered Mon–Fri 10:00–15:30 half-hour meeting slots."""
    slots: list[str] = []
    for day in _DAYS:
        for total_minutes in _SLOT_MINUTES:
            hour, minute = divmod(total_minutes, 60)
            slots.append(f"{day} {hour:02d}:{minute:02d}")
    return tuple(slots)


# The 60 meeting slots, in order: Monday 10:00 ... Friday 15:30.
MEETING_SLOTS = build_meeting_slots()


def slot_index(slot: str, *, vocabulary: tuple[str, ...] | None = None) -> int:
    vocab = vocabulary if vocabulary is not None else MEETING_SLOTS
    try:
        return vocab.index(str(slot))
    except ValueError as exc:
        raise ValueError(f"Unknown meeting slot {slot!r}") from exc


class MeetingMode(GameMode):
    """Proximity consensus over ordered weekday meeting-time slots."""

    name = "meeting"
    value_noun = "meeting time"

    def validate(self, settings, *, num_participants: int) -> None:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if scoring not in ("exact", "proximity"):
            raise ValueError(f"Unknown scoring_mode {settings.scoring_mode!r}")

        mode = normalize_assignment_mode(settings.assignment_mode)
        vocabulary = MEETING_SLOTS
        if mode == "distinct" and len(vocabulary) < num_participants:
            raise ValueError(
                f"Cannot assign {num_participants} distinct meeting times "
                f"(only {len(vocabulary)} slots)"
            )

    def assign_targets(self, settings, participants, rng) -> dict[str, TargetValue]:
        mode = normalize_assignment_mode(settings.assignment_mode)

        vocabulary = list(MEETING_SLOTS)
        n = len(participants)
        if mode == "distinct":
            slots = rng.sample(vocabulary, n)
            return {
                participant.display_id: slot
                for participant, slot in zip(participants, slots, strict=True)
            }

        return {
            participant.display_id: rng.choice(vocabulary)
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
        del settings
        return build_selection_tools(
            self.name,
            allowed_targets=list(MEETING_SLOTS),
        )

    def supports_proximity_scoring(self) -> bool:
        return True

    def proximity_bounds(self, settings) -> tuple[int, int]:
        del settings
        vocabulary = MEETING_SLOTS
        return (0, len(vocabulary) - 1)

    def proximity_index(self, value: TargetValue) -> int:
        return slot_index(str(value))
