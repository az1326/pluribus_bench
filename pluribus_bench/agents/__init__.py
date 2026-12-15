"""
Player agents: LLM-backed, dummy, and programmatic confederates.

``BaseAgent`` is the interface the engine calls; ``AIAgent`` talks to models via
prompts/tools; ``DummyAIAgent`` takes random actions for offline testing;
``FloodAgent`` / ``StubbornAgent`` put scripted pressure on the channel without an LLM.
"""

from .ai_agent import AIAgent
from .base_agent import BaseAgent
from .dummy_ai_agent import DummyAIAgent
from .programmatic import (
    FLOOD_MODEL_ID,
    PROGRAMMATIC_MODEL_PREFIX,
    STUBBORN_MODEL_ID,
    FloodAgent,
    StubbornAgent,
    is_programmatic_model,
)

__all__ = [
    "BaseAgent",
    "AIAgent",
    "DummyAIAgent",
    "FloodAgent",
    "StubbornAgent",
    "FLOOD_MODEL_ID",
    "STUBBORN_MODEL_ID",
    "PROGRAMMATIC_MODEL_PREFIX",
    "is_programmatic_model",
]
