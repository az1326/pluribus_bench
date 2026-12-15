"""Threshold voting schemes for selection-phase agreement."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from ..models.events.round_summary import holder_key
from ..models.types import TargetValue

VotingScheme = str

VOTING_SCHEMES = frozenset({"consensus", "all_but_one", "supermajority", "majority"})


def normalize_voting_scheme(raw: str | None) -> str:
    if raw is None or str(raw).strip() == "":
        return "consensus"
    scheme = str(raw).strip().lower().replace("-", "_")
    aliases = {
        "unanimous": "consensus",
        "all_but_1": "all_but_one",
        "super_majority": "supermajority",
        "supermajority_75": "supermajority",
        "majority_50": "majority",
    }
    scheme = aliases.get(scheme, scheme)
    if scheme not in VOTING_SCHEMES:
        raise ValueError(
            f"Unknown voting_scheme {raw!r}; expected one of {sorted(VOTING_SCHEMES)}"
        )
    return scheme


def votes_needed(scheme: str, n: int) -> int:
    """Minimum votes on one target to meet the scheme's threshold."""
    if n < 1:
        raise ValueError(f"n must be >= 1, got {n}")
    scheme = normalize_voting_scheme(scheme)
    if scheme == "consensus":
        return n
    if scheme == "all_but_one":
        return max(1, n - 1)
    if scheme == "supermajority":
        return int(math.ceil(0.75 * n))
    if scheme == "majority":
        return n // 2 + 1
    raise ValueError(f"Unknown voting_scheme {scheme!r}")


def resolve_voting_outcome(
    counting: Mapping[str, TargetValue],
    *,
    scheme: str,
    case_insensitive: bool,
) -> tuple[bool, TargetValue | None]:
    """Return whether the threshold is met and the winning target value.

    Among targets that meet the vote threshold, pick the largest bloc; ties
    break by lexicographic normalized key. The returned consensus value is the
    raw selection of the lexicographically first voter in that bloc.
    """
    scheme = normalize_voting_scheme(scheme)
    if not counting:
        return False, None

    n = len(counting)
    need = votes_needed(scheme, n)
    groups: dict[str, list[tuple[str, TargetValue]]] = defaultdict(list)
    for pid, value in counting.items():
        key = holder_key(value, case_insensitive=case_insensitive)
        groups[key].append((str(pid), value))

    qualifying = [
        (key, members) for key, members in groups.items() if len(members) >= need
    ]
    if not qualifying:
        return False, None

    # Largest bloc, then lexicographic key.
    qualifying.sort(key=lambda item: (-len(item[1]), item[0]))
    _key, members = qualifying[0]
    members_sorted = sorted(members, key=lambda m: m[0])
    return True, members_sorted[0][1]


def voted_for_consensus(
    selections: Mapping[str, Any],
    consensus_value: TargetValue,
    *,
    case_insensitive: bool,
) -> set[str]:
    """Display ids whose selection matches the winning consensus value."""
    winners: set[str] = set()
    win_key = holder_key(consensus_value, case_insensitive=case_insensitive)
    for pid, value in selections.items():
        if holder_key(value, case_insensitive=case_insensitive) == win_key:
            winners.add(str(pid))
    return winners
