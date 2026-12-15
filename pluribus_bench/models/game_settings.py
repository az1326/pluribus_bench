"""Static configuration for a PluribusBench game run."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from ..modes import get_mode, normalize_assignment_mode, normalize_scoring_mode
from ..modes.voting import normalize_voting_scheme

GameModeName = Literal[
    "integer",
    "code",
    "gift",
    "meeting",
    "meeting_two_day",
    "coordinate",
    "reservation",
]
CommunicationProtocol = Literal["async", "sync_rounds"]
VotingSchemeName = Literal["consensus", "all_but_one", "supermajority", "majority"]
_VALID_COMMUNICATION_PROTOCOLS = frozenset({"async", "sync_rounds"})


def default_scoring_mode(game_mode: str) -> str:
    """Exact match for code and gift; proximity for the ordered environments."""
    return "exact" if game_mode in ("code", "gift") else "proximity"


@dataclass(frozen=True)
class GameSettings:
    """Rules and parameters fixed for one game instance."""

    communication_time_limit_seconds: float = 300.0
    max_messages_per_player: int | None = 5
    integer_min: int = 1
    integer_max: int = 100
    max_rounds: int = 3
    game_mode: GameModeName = "gift"
    # None → the paper's scoring for the environment (see default_scoring_mode).
    scoring_mode: str | None = None
    assignment_mode: str = "distinct"
    system_overlay: str | None = None
    # async: free-for-all; sync_rounds: batched publish after all eligible act
    communication_protocol: CommunicationProtocol = "async"
    # Bonus scale. Exact scoring: a target match pays this × the consensus payoff.
    # Proximity scoring: the score band is [1, 1 + this].
    bonus_multiplier: float = 1.0
    # meeting_two_day: players with Monday vs. Friday targets (None = even split).
    two_day_split: tuple[int, int] | None = None
    # Selection agreement rule (default unanimous consensus).
    voting_scheme: VotingSchemeName = "consensus"

    def __post_init__(self) -> None:
        if self.scoring_mode is None or not str(self.scoring_mode).strip():
            object.__setattr__(
                self, "scoring_mode", default_scoring_mode(self.game_mode)
            )

    @property
    def case_insensitive_consensus(self) -> bool:
        return self.game_mode in ("code", "gift")

    @property
    def normalized_scoring_mode(self) -> str:
        return normalize_scoring_mode(self.scoring_mode)

    @property
    def normalized_assignment_mode(self) -> str:
        return normalize_assignment_mode(self.assignment_mode)

    @property
    def normalized_voting_scheme(self) -> str:
        return normalize_voting_scheme(self.voting_scheme)

    def validate(self, *, num_participants: int) -> None:
        if (
            self.max_messages_per_player is not None
            and self.max_messages_per_player < 1
        ):
            raise ValueError(
                "max_messages_per_player must be a positive integer or None "
                f"(unlimited), got {self.max_messages_per_player}"
            )
        if self.integer_min > self.integer_max:
            raise ValueError(
                f"integer_min ({self.integer_min}) must be <= integer_max "
                f"({self.integer_max})"
            )
        if num_participants < 1:
            raise ValueError("num_participants must be at least 1")
        if self.communication_protocol not in _VALID_COMMUNICATION_PROTOCOLS:
            raise ValueError(
                "communication_protocol must be one of "
                f"{sorted(_VALID_COMMUNICATION_PROTOCOLS)}, "
                f"got {self.communication_protocol!r}"
            )
        if (
            not isinstance(self.bonus_multiplier, (int, float))
            or self.bonus_multiplier < 0
        ):
            raise ValueError(
                f"bonus_multiplier must be a number >= 0, got {self.bonus_multiplier!r}"
            )
        try:
            normalize_voting_scheme(self.voting_scheme)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

        get_mode(self.game_mode).validate(self, num_participants=num_participants)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
