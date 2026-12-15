"""
PluribusBench: multi-party consensus negotiation environments for LLM agents.

Public entry points for running a game (``Game``), constructing agents, and
reading core settings / observations. Prefer importing from subpackages for
engine, modes, prompts, and experiments details.
"""

from .agents import AIAgent, BaseAgent, DummyAIAgent
from .engine import Game
from .models import AgentObservation, GameSettings

__all__ = [
    "Game",
    "BaseAgent",
    "AIAgent",
    "DummyAIAgent",
    "GameSettings",
    "AgentObservation",
]
