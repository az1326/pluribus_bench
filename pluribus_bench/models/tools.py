"""Tool name enum and JSON schemas for agent actions."""

from enum import Enum
from typing import Any

# Shortest wait an agent can request with the wait tool.
MIN_WAIT_SECONDS = 1


class ToolName(str, Enum):
    SPEAK = "speak"
    WAIT = "wait"
    END_COMMUNICATION = "end_communication"
    SELECT_TARGET = "select_target"


def _tool(
    name: ToolName, description: str, parameters: dict[str, Any]
) -> dict[str, Any]:
    return {"name": name.value, "description": description, "parameters": parameters}


def build_communication_tools(
    *,
    can_speak: bool,
    can_end: bool,
) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []

    if can_speak:
        tools.append(
            _tool(
                ToolName.SPEAK,
                "Send a message to the public channel visible to all participants.",
                {
                    "type": "object",
                    "properties": {
                        "rationale": {"type": "string"},
                        "message": {"type": "string"},
                    },
                    "required": ["rationale", "message"],
                },
            )
        )

    tools.append(
        _tool(
            ToolName.WAIT,
            "Wait the specified number of seconds before taking another communication action. "
            "You will not be prompted again until the wait expires or communication ends.",
            {
                "type": "object",
                "properties": {
                    "rationale": {"type": "string"},
                    "duration_seconds": {
                        "type": "integer",
                        "minimum": MIN_WAIT_SECONDS,
                    },
                },
                "required": ["rationale", "duration_seconds"],
            },
        )
    )

    if can_end:
        tools.append(
            _tool(
                ToolName.END_COMMUNICATION,
                "End your participation in this communication phase. ",
                {
                    "type": "object",
                    "properties": {
                        "rationale": {"type": "string"},
                    },
                    "required": ["rationale"],
                },
            )
        )

    return tools


def build_selection_tools(
    game_mode: str,
    *,
    integer_min: int | None = None,
    integer_max: int | None = None,
    allowed_targets: list[str] | None = None,
    allowed_rooms: list[int] | None = None,
) -> list[dict[str, Any]]:
    """Build the unified ``select_target`` tool with mode-specific ``target`` schema."""
    description = "Pick the target you believe the group should converge on."
    if game_mode in ("code", "gift"):
        description += " Matching is case-insensitive."
    elif game_mode in ("meeting", "meeting_two_day"):
        description += (
            " Choose one of the allowed weekday half-hour meeting slots "
            "(Monday–Friday, 10:00–15:30)."
        )
    elif game_mode == "coordinate":
        description += " Choose an integer (x, y) coordinate inside the allowed square."
    elif game_mode == "reservation":
        description += (
            " Choose a meeting time and a room number from the allowed options."
        )

    if game_mode == "integer":
        if integer_min is None or integer_max is None:
            raise ValueError(
                "integer_min and integer_max are required for integer selection tools"
            )
        target_schema: dict[str, Any] = {
            "type": "integer",
            "minimum": integer_min,
            "maximum": integer_max,
        }
    elif game_mode == "coordinate":
        if integer_min is None or integer_max is None:
            raise ValueError(
                "integer_min and integer_max are required for coordinate selection tools"
            )
        target_schema = {
            "type": "object",
            "properties": {
                "x": {
                    "type": "integer",
                    "minimum": integer_min,
                    "maximum": integer_max,
                },
                "y": {
                    "type": "integer",
                    "minimum": integer_min,
                    "maximum": integer_max,
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        }
    elif game_mode in ("meeting", "meeting_two_day"):
        if not allowed_targets:
            raise ValueError("allowed_targets is required for meeting selection tools")
        target_schema = {
            "type": "string",
            "enum": list(allowed_targets),
        }
    elif game_mode == "reservation":
        if not allowed_targets or not allowed_rooms:
            raise ValueError(
                "allowed_targets and allowed_rooms are required for "
                "reservation selection tools"
            )
        target_schema = {
            "type": "object",
            "properties": {
                "time": {"type": "string", "enum": list(allowed_targets)},
                "room": {"type": "integer", "enum": list(allowed_rooms)},
            },
            "required": ["time", "room"],
            "additionalProperties": False,
        }
    elif game_mode in ("code", "gift"):
        target_schema = {
            "type": "string",
            "minLength": 1,
        }
    else:
        raise ValueError(f"Unknown game_mode {game_mode!r}")

    return [
        _tool(
            ToolName.SELECT_TARGET,
            description,
            {
                "type": "object",
                "properties": {
                    "rationale": {"type": "string"},
                    "target": target_schema,
                },
                "required": ["rationale", "target"],
            },
        )
    ]
