"""
Episode orchestration.

Runs rounds (communication → selection → summary), validates actions, builds
agent views, and persists state/logs. Delegates target dealing and scoring
rules to ``modes``; uses ``assignment`` only to resolve integer ranges for
selection bounds.
"""

from .game import Game

__all__ = ["Game"]
