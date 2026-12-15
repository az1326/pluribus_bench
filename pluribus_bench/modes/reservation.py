"""Reservation environment — meeting slot × room with scaled Manhattan proximity."""

from __future__ import annotations

from typing import Any

from ..models.tools import build_selection_tools
from .base import GameMode
from .meeting import MEETING_SLOTS, slot_index
from .utils import (
    TargetValue,
    find_bonus_winners,
    is_proximity_scoring,
    manhattan_proximity_rewards,
    normalize_assignment_mode,
    normalize_scoring_mode,
)

# Room numbers 2005, 2010, ..., 2495 inclusive.
ROOM_MIN = 2005
ROOM_MAX = 2495
ROOM_STEP = 5


def build_rooms() -> tuple[int, ...]:
    return tuple(range(ROOM_MIN, ROOM_MAX + 1, ROOM_STEP))


def format_reservation(time_slot: str, room: int) -> str:
    return f"{time_slot} @ {int(room)}"


def parse_reservation(
    value: TargetValue,
    *,
    slots: tuple[str, ...] | None = None,
    rooms: tuple[int, ...] | None = None,
) -> tuple[str, int]:
    if isinstance(value, dict):
        if "time" not in value or "room" not in value:
            raise ValueError(f"Invalid reservation object {value!r}")
        time_slot = str(value["time"]).strip()
        room = int(value["room"])
    else:
        text = str(value).strip()
        if " @ " not in text:
            raise ValueError(
                f"Invalid reservation {value!r}; expected '<time> @ <room>'"
            )
        time_slot, room_text = text.rsplit(" @ ", 1)
        time_slot = time_slot.strip()
        room = int(room_text.strip())

    vocab = slots if slots is not None else MEETING_SLOTS
    room_vocab = rooms if rooms is not None else build_rooms()
    if time_slot not in vocab:
        raise ValueError(f"Unknown meeting time {time_slot!r}")
    if room not in room_vocab:
        raise ValueError(f"Unknown room {room}")
    return time_slot, room


class ReservationMode(GameMode):
    """Proximity consensus over (meeting time, room) with equal-weight Manhattan."""

    name = "reservation"
    value_noun = "reservation"

    def validate(self, settings, *, num_participants: int) -> None:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if scoring not in ("exact", "proximity"):
            raise ValueError(f"Unknown scoring_mode {settings.scoring_mode!r}")

        mode = normalize_assignment_mode(settings.assignment_mode)
        slots = MEETING_SLOTS
        rooms = build_rooms()
        pool_size = len(slots) * len(rooms)
        if mode == "distinct" and pool_size < num_participants:
            raise ValueError(
                f"Cannot assign {num_participants} distinct reservations "
                f"(only {pool_size} time×room pairs)"
            )

    def assign_targets(self, settings, participants, rng) -> dict[str, TargetValue]:
        mode = normalize_assignment_mode(settings.assignment_mode)

        slots = list(MEETING_SLOTS)
        rooms = list(build_rooms())
        n = len(participants)
        if mode == "distinct":
            pool = [format_reservation(slot, room) for slot in slots for room in rooms]
            values = rng.sample(pool, n)
            return {
                participant.display_id: value
                for participant, value in zip(participants, values, strict=True)
            }

        return {
            participant.display_id: format_reservation(
                rng.choice(slots), rng.choice(rooms)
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
        del settings
        return build_selection_tools(
            self.name,
            allowed_targets=list(MEETING_SLOTS),
            allowed_rooms=list(build_rooms()),
        )

    def supports_proximity_scoring(self) -> bool:
        return True

    def _scaled_coords(self, value: TargetValue) -> tuple[float, float]:
        """Scale time and room indices into [0, 1] so each axis weighs equally."""
        slots = MEETING_SLOTS
        rooms = build_rooms()
        time_slot, room = parse_reservation(value, slots=slots, rooms=rooms)
        t = slot_index(time_slot, vocabulary=slots) / float(len(slots) - 1)
        r = rooms.index(room) / float(len(rooms) - 1)
        return (t, r)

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
        # Each axis is in [0, 1], so max Manhattan distance is 2.
        return manhattan_proximity_rewards(
            participant_ids=participant_ids,
            target_coords={
                pid: self._scaled_coords(value) for pid, value in targets.items()
            },
            consensus_coords=self._scaled_coords(consensus_value),
            max_distance=2.0,
            round_num=round_num,
            bonus_multiplier=float(getattr(settings, "bonus_multiplier", 1.0)),
        )
