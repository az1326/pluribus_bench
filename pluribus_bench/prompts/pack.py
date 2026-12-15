"""Per-agent system prompt pack."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..models.game_settings import GameSettings
from .system_prompt import build_system_prompt

Phase = Literal["communication", "selection"]


@dataclass(frozen=True)
class PromptPack:
    agent_name: str
    game_settings: GameSettings
    system_template: str

    @classmethod
    def create(cls, agent_name: str, game_settings: GameSettings) -> PromptPack:
        return cls(
            agent_name=agent_name,
            game_settings=game_settings,
            system_template=build_system_prompt(game_settings=game_settings),
        )

    def format_system(self, *, num_participants: int) -> str:
        return self.system_template.format(
            agent_name=self.agent_name,
            num_participants=num_participants,
        )
