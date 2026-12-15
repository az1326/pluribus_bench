"""Factory function for creating actions from dictionaries."""

from typing import Any

from .base import BaseAction
from .end_communication import EndCommunicationAction
from .malformed import MalformedAction
from .select_target import SelectTargetAction
from .speak import SpeakAction
from .unknown import UnknownAction
from .wait import WaitAction


def _parameters_dict(data: dict[str, Any]) -> dict[str, Any]:
    params = data.get("parameters")
    if isinstance(params, dict):
        return params
    return {}


def action_from_dict(data: dict[str, Any]) -> BaseAction:
    tool_name = data.get("tool", "")
    action_type = (
        tool_name.lower() if isinstance(tool_name, str) else str(tool_name).lower()
    )

    action_map = {
        "speak": SpeakAction,
        "wait": WaitAction,
        "end_communication": EndCommunicationAction,
        "end": EndCommunicationAction,
        "select_target": SelectTargetAction,
        "malformed": MalformedAction,
        "unknown": UnknownAction,
    }

    action_class = action_map.get(action_type)
    if action_class is None:
        return UnknownAction(
            action_idx=data.get("action_idx", 0),
            rationale=_parameters_dict(data).get("rationale", ""),
            action_type=action_type,
            raw_data=data,
        )

    try:
        params = _parameters_dict(data)
        action_data = {"action_idx": data.get("action_idx", 0), **params}
        return action_class.from_dict(action_data)
    except (KeyError, TypeError, ValueError) as e:
        return MalformedAction(
            action_idx=data.get("action_idx", 0),
            rationale=_parameters_dict(data).get("rationale", ""),
            raw_response=str(data),
            error=str(e),
        )
