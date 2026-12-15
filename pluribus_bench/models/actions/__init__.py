"""
Agent action types and deserialization.

Defines the structured actions agents may emit (speak, wait, end communication,
select target, plus malformed/unknown) and ``action_from_dict`` for parsing.
"""

from .base import BaseAction
from .end_communication import EndCommunicationAction
from .factory import action_from_dict
from .malformed import MalformedAction
from .select_target import SelectTargetAction
from .speak import SpeakAction
from .unknown import UnknownAction
from .wait import WaitAction

__all__ = [
    "BaseAction",
    "SpeakAction",
    "WaitAction",
    "EndCommunicationAction",
    "SelectTargetAction",
    "MalformedAction",
    "UnknownAction",
    "action_from_dict",
]
