"""
Game protocol and runtime data types.

Owns settings, state snapshots, agent observations, tools schemas, exceptions,
and the ``actions`` / ``events`` subpackages.
"""

from .agent_observation import AgentObservation, CommunicationContext, SelectionContext
from .exceptions import (
    DuplicateAgentException,
    InvalidActionException,
    LLMException,
    StaleActionException,
    UnavailableActionException,
)
from .game_settings import GameSettings
from .game_state import GameState, PublicMessage
from .types import TargetValue

__all__ = [
    "AgentObservation",
    "CommunicationContext",
    "SelectionContext",
    "GameSettings",
    "GameState",
    "PublicMessage",
    "TargetValue",
    "DuplicateAgentException",
    "LLMException",
    "InvalidActionException",
    "StaleActionException",
    "UnavailableActionException",
]
