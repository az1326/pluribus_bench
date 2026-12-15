"""Gift environment — agree on one item from a fixed list of everyday gifts."""

from __future__ import annotations

from typing import Any

from ..models.tools import build_selection_tools
from .base import GameMode
from .utils import (
    TargetValue,
    find_bonus_winners,
    normalize_assignment_mode,
    normalize_scoring_mode,
)

# The 40 gifts players are assigned and choose from.
GIFTS: tuple[str, ...] = (
    "ceramic mug",
    "scented candle",
    "knit scarf",
    "hardcover novel",
    "desk plant",
    "photo frame",
    "leather wallet",
    "gourmet chocolate box",
    "stainless water bottle",
    "board game",
    "jigsaw puzzle",
    "lined journal",
    "bag of coffee beans",
    "tea sampler",
    "portable phone charger",
    "small bluetooth speaker",
    "cookbook",
    "yoga mat",
    "sunglasses",
    "canvas tote bag",
    "desk organizer",
    "hand cream set",
    "winter beanie",
    "art print",
    "coaster set",
    "travel toiletry pouch",
    "enamel pin set",
    "throw pillow",
    "pair of wool socks",
    "kitchen utensil set",
    "portable umbrella",
    "bluetooth sleep mask",
    "herb growing kit",
    "insulated lunch bag",
    "playing card deck",
    "wireless mouse",
    "phone pop socket",
    "reusable notebook",
    "candle warmer lamp",
    "mini desk fan",
)


class GiftMode(GameMode):
    """Exact-match consensus over gifts from a fixed everyday-gift list."""

    name = "gift"
    value_noun = "gift"

    def validate(self, settings, *, num_participants: int) -> None:
        scoring = normalize_scoring_mode(settings.scoring_mode)
        if scoring == "proximity":
            raise ValueError(
                "proximity scoring is only supported in integer, coordinate, meeting, meeting_two_day, or reservation mode"
            )
        if scoring != "exact":
            raise ValueError(f"Unknown scoring_mode {settings.scoring_mode!r}")

        mode = normalize_assignment_mode(settings.assignment_mode)
        if mode == "distinct":
            vocabulary = GIFTS
            if len(vocabulary) < num_participants:
                raise ValueError(
                    f"Cannot assign {num_participants} distinct gifts "
                    f"(only {len(vocabulary)} gifts)"
                )

    def assign_targets(self, settings, participants, rng) -> dict[str, TargetValue]:
        mode = normalize_assignment_mode(settings.assignment_mode)

        vocabulary = list(GIFTS)
        n = len(participants)
        if mode == "distinct":
            gifts = rng.sample(vocabulary, n)
            return {
                participant.display_id: gift
                for participant, gift in zip(participants, gifts, strict=True)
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
        del settings
        return find_bonus_winners(
            targets=targets,
            consensus_value=consensus_value,
            case_insensitive=True,
        )

    def selection_tools(self, settings) -> list[dict[str, Any]]:
        del settings
        return build_selection_tools(self.name)
