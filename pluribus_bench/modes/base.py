"""Abstract game-mode interface for PluribusBench."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..paths import package_root
from .utils import TargetValue

if TYPE_CHECKING:
    from ..models.game_settings import GameSettings


class GameMode(ABC):
    """One PluribusBench environment."""

    name: str
    value_noun: str

    @abstractmethod
    def validate(self, settings: GameSettings, *, num_participants: int) -> None:
        """Raise ValueError / NotImplementedError if settings are invalid."""

    @abstractmethod
    def assign_targets(
        self,
        settings: GameSettings,
        participants: Sequence[Any],
        rng: Any,
    ) -> dict[str, TargetValue]:
        """Assign one target value per participant."""

    @abstractmethod
    def bonus_winners(
        self,
        settings: GameSettings,
        *,
        targets: dict[str, TargetValue],
        consensus_value: TargetValue,
    ) -> list[str]:
        """Return player ids that achieve the bonus goal for this consensus."""

    @abstractmethod
    def selection_tools(self, settings: GameSettings) -> list[dict[str, Any]]:
        """Tool schemas available during the selection phase."""

    def default_system_template_path(self) -> Path:
        """Baseline system prompt for this mode (the code prompt if it has none)."""
        templates = package_root() / "prompts" / "templates"
        own = templates / self.name / "system.md"
        return own if own.is_file() else templates / "code" / "system.md"

    def supports_proximity_scoring(self) -> bool:
        return False

    def proximity_bounds(self, settings: GameSettings) -> tuple[int, int]:
        raise NotImplementedError(
            f"{self.name} mode does not support proximity scoring"
        )

    def proximity_index(self, value: TargetValue) -> int:
        raise NotImplementedError(
            f"{self.name} mode does not support proximity scoring"
        )

    def compute_proximity_rewards(
        self,
        settings: GameSettings,
        *,
        participant_ids: list[str],
        targets: dict[str, TargetValue],
        consensus_value: TargetValue,
        round_num: int,
        scoring_mode: str,
    ) -> dict[str, float]:
        """Default: encode values to 1-D indices and use shared proximity math."""
        from .utils import compute_episode_rewards

        lo, hi = self.proximity_bounds(settings)
        encoded_targets = {
            pid: self.proximity_index(value) for pid, value in targets.items()
        }
        encoded_consensus = self.proximity_index(consensus_value)
        return compute_episode_rewards(
            participant_ids=participant_ids,
            consensus_reached=True,
            round_num=round_num,
            bonus_winners=[],
            scoring_mode=scoring_mode,
            targets=encoded_targets,
            consensus_value=encoded_consensus,
            integer_min=lo,
            integer_max=hi,
            bonus_multiplier=float(getattr(settings, "bonus_multiplier", 1.0)),
        )
