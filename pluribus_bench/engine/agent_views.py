"""Build agent observations from game state."""

from __future__ import annotations

from ..agents.base_agent import BaseAgent
from ..models.agent_observation import AgentObservation
from ..models.events import BaseEvent
from ..models.game_settings import GameSettings
from ..models.game_state import GameState
from ..models.types import TargetValue


def build_agent_observation(
    agent: BaseAgent,
    settings: GameSettings,
    state: GameState,
    past_events: list[BaseEvent],
    targets: dict[str, TargetValue],
) -> AgentObservation:
    return AgentObservation(
        settings=settings,
        state=state,
        past_events=past_events,
        target=targets[agent.display_id],
    )
