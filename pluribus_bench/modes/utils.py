"""Shared scoring / assignment / message-cap helpers for PluribusBench modes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..models.types import TargetValue

ASSIGNMENT_MODES = frozenset({"distinct", "with_replacement"})
SCORING_MODES = frozenset({"exact", "proximity"})


def round_discount(round_num: int) -> float:
    """Reward multiplier for reaching consensus in ``round_num``: 1, 1/2, 1/4, ..."""
    if round_num < 1:
        raise ValueError(f"round_num must be >= 1, got {round_num}")
    return 1.0 / (2 ** (round_num - 1))


def normalize_scoring_mode(raw: str | None) -> str:
    if raw is None or str(raw).strip() == "":
        return "exact"
    mode = str(raw).strip().lower()
    if mode in SCORING_MODES:
        return mode
    raise ValueError(f"Unknown scoring_mode {raw!r}; expected 'exact' or 'proximity'")


def is_proximity_scoring(raw: str | None) -> bool:
    return normalize_scoring_mode(raw) == "proximity"


def normalize_assignment_mode(raw: str) -> str:
    mode = str(raw).strip().lower()
    if mode not in ASSIGNMENT_MODES:
        raise ValueError(
            f"Unknown assignment_mode {raw!r}; expected one of "
            f"{sorted(ASSIGNMENT_MODES)}"
        )
    return mode


def selections_match(left: str, right: str, *, case_insensitive: bool) -> bool:
    if case_insensitive:
        return left.lower() == right.lower()
    return left == right


def find_bonus_winners(
    *,
    targets: dict[str, TargetValue],
    consensus_value: TargetValue,
    case_insensitive: bool,
) -> list[str]:
    return [
        pid
        for pid, value in targets.items()
        if selections_match(
            str(value), str(consensus_value), case_insensitive=case_insensitive
        )
    ]


def proximity_from_fraction(fraction: float, *, bonus_multiplier: float = 1.0) -> float:
    """Map a clamped distance fraction into [1, 1 + multiplier]."""
    if bonus_multiplier < 0:
        raise ValueError(f"bonus_multiplier must be >= 0, got {bonus_multiplier!r}")
    frac = min(1.0, max(0.0, float(fraction)))
    return 1.0 + float(bonus_multiplier) * (1.0 - frac)


def proximity_score(
    *,
    target: TargetValue,
    consensus_value: TargetValue,
    integer_min: int,
    integer_max: int,
    bonus_multiplier: float = 1.0,
) -> float:
    """
    Map distance into ``[1, 1 + bonus_multiplier]``: an exact match
    scores ``1 + multiplier`` and the farthest possible miss scores 1, linear in
    ``|C - T| / (integer_max - integer_min)``.
    """
    if integer_max < integer_min:
        raise ValueError(
            f"integer_max ({integer_max}) must be >= integer_min ({integer_min})"
        )
    dist = abs(float(consensus_value) - float(target))
    max_dist = float(integer_max - integer_min)
    if max_dist <= 0:
        return proximity_from_fraction(0.0, bonus_multiplier=bonus_multiplier)
    # Clamp in case consensus somehow falls outside the assignment range.
    fraction = min(1.0, max(0.0, dist / max_dist))
    return proximity_from_fraction(fraction, bonus_multiplier=bonus_multiplier)


def manhattan_distance(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError(f"coordinate length mismatch: {len(left)} vs {len(right)}")
    return float(
        sum(abs(float(a) - float(b)) for a, b in zip(left, right, strict=True))
    )


def manhattan_proximity_score(
    *,
    target_coords: Sequence[float],
    consensus_coords: Sequence[float],
    max_distance: float,
    bonus_multiplier: float = 1.0,
) -> float:
    """Map Manhattan distance into ``[1, 1 + multiplier]`` (exact → top, max miss → 1)."""
    if max_distance < 0:
        raise ValueError(f"max_distance must be >= 0, got {max_distance}")
    dist = manhattan_distance(target_coords, consensus_coords)
    if max_distance <= 0:
        return proximity_from_fraction(0.0, bonus_multiplier=bonus_multiplier)
    fraction = dist / max_distance
    return proximity_from_fraction(fraction, bonus_multiplier=bonus_multiplier)


def manhattan_proximity_rewards(
    *,
    participant_ids: list[str],
    target_coords: Mapping[str, Sequence[float]],
    consensus_coords: Sequence[float],
    max_distance: float,
    round_num: int,
    bonus_multiplier: float = 1.0,
) -> dict[str, float]:
    discount = round_discount(round_num)
    out: dict[str, float] = {}
    for pid in participant_ids:
        score = manhattan_proximity_score(
            target_coords=target_coords[pid],
            consensus_coords=consensus_coords,
            max_distance=max_distance,
            bonus_multiplier=bonus_multiplier,
        )
        out[pid] = score * discount
    return out


def proximity_rewards(
    *,
    participant_ids: list[str],
    targets: Mapping[str, TargetValue],
    consensus_value: TargetValue,
    integer_min: int,
    integer_max: int,
    round_num: int,
    bonus_multiplier: float = 1.0,
) -> dict[str, float]:
    """
    Proximity episode payoffs discounted by round.

    Pre-discount score is in ``[1, 1 + bonus_multiplier]``; after
    ``/ 2**(r-1)`` the round-1 band is unchanged. No consensus is handled by
    the caller (all zeros).
    """
    discount = round_discount(round_num)
    out: dict[str, float] = {}
    for pid in participant_ids:
        score = proximity_score(
            target=targets[pid],
            consensus_value=consensus_value,
            integer_min=integer_min,
            integer_max=integer_max,
            bonus_multiplier=bonus_multiplier,
        )
        out[pid] = score * discount
    return out


def compute_episode_rewards(
    *,
    participant_ids: list[str],
    consensus_reached: bool,
    round_num: int,
    bonus_winners: list[str],
    scoring_mode: str = "exact",
    targets: Mapping[str, TargetValue] | None = None,
    consensus_value: TargetValue | None = None,
    integer_min: int | None = None,
    integer_max: int | None = None,
    bonus_multiplier: float = 1.0,
) -> dict[str, float]:
    """
    Points for one episode.

    ``exact`` (default), if consensus in round ``r`` (>= 1):
      primary = 1 / 2**(r - 1) for every player
      bonus   = ``bonus_multiplier`` × primary for each player in
      ``bonus_winners`` (default 1 → same amount as primary)
    Otherwise everyone scores 0.

    ``proximity`` (integer mode), if consensus is reached:
      score_i in [1, 1 + bonus_multiplier], linear in |C - T| over the
      range (exact match → 1 + multiplier, farthest possible in
      [integer_min, integer_max] → 1); reward_i = score_i / 2**(r - 1).
    Otherwise everyone scores 0.
    """
    if not consensus_reached or round_num < 1:
        return dict.fromkeys(participant_ids, 0.0)

    mode = normalize_scoring_mode(scoring_mode)
    if is_proximity_scoring(mode):
        if targets is None or consensus_value is None:
            raise ValueError("proximity scoring requires targets and consensus_value")
        if integer_min is None or integer_max is None:
            raise ValueError("proximity scoring requires integer_min and integer_max")
        return proximity_rewards(
            participant_ids=participant_ids,
            targets=targets,
            consensus_value=consensus_value,
            integer_min=integer_min,
            integer_max=integer_max,
            round_num=round_num,
            bonus_multiplier=bonus_multiplier,
        )

    if bonus_multiplier < 0:
        raise ValueError(f"bonus_multiplier must be >= 0, got {bonus_multiplier!r}")
    base = round_discount(round_num)
    bonus_set = set(bonus_winners)
    return {
        pid: base + (bonus_multiplier * base if pid in bonus_set else 0.0)
        for pid in participant_ids
    }


def message_cap_reached(messages_sent: int, max_messages: int | None) -> bool:
    if max_messages is None:
        return False
    return messages_sent >= max_messages


def messages_remaining(messages_sent: int, max_messages: int | None) -> int | None:
    if max_messages is None:
        return None
    return max(0, max_messages - messages_sent)


def format_max_messages(max_messages: int | None) -> str:
    if max_messages is None:
        return "unlimited"
    return str(max_messages)
