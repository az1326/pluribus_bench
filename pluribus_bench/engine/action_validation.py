"""Post-parse validation of agent actions."""

from ..models.actions import (
    BaseAction,
    EndCommunicationAction,
    MalformedAction,
    SelectTargetAction,
    SpeakAction,
    UnknownAction,
    WaitAction,
)
from ..models.exceptions import (
    InvalidActionException,
    StaleActionException,
    UnavailableActionException,
)
from ..models.tools import MIN_WAIT_SECONDS


def _require_action_idx(
    action: BaseAction, expected_action_idx: int, phase: str
) -> None:
    if action.action_idx != expected_action_idx:
        raise StaleActionException(f"{phase} action is stale.")


def validate_communication_action(
    action: BaseAction,
    expected_action_idx: int,
    *,
    can_speak: bool,
    can_end: bool,
    time_remaining: float,
) -> None:
    _require_action_idx(action, expected_action_idx, "Communication")

    if isinstance(action, UnknownAction):
        raise InvalidActionException(f"Invalid tool name: {action.action_type}")
    if isinstance(action, MalformedAction):
        raise InvalidActionException(f"Malformed action: {action.error}")

    if isinstance(action, SpeakAction):
        if not can_speak:
            raise UnavailableActionException(
                "Speak is not available (message limit reached)."
            )
        if not action.message.strip():
            raise InvalidActionException("Message cannot be empty.")
        return

    if isinstance(action, WaitAction):
        if action.duration_seconds < MIN_WAIT_SECONDS:
            raise InvalidActionException(
                f"Wait duration must be at least {MIN_WAIT_SECONDS} second(s)."
            )
        return

    if isinstance(action, EndCommunicationAction):
        if not can_end:
            raise UnavailableActionException("End communication is not available.")
        return

    if isinstance(action, SelectTargetAction):
        raise InvalidActionException(
            "Selection actions are not valid during communication."
        )

    raise InvalidActionException(f"Unexpected action type: {type(action).__name__}")


def validate_selection_action(
    action: BaseAction,
    expected_action_idx: int,
    *,
    game_mode: str,
    integer_min: int | None = None,
    integer_max: int | None = None,
) -> None:
    _require_action_idx(action, expected_action_idx, "Selection")

    if isinstance(action, UnknownAction):
        raise InvalidActionException(f"Invalid tool name: {action.action_type}")
    if isinstance(action, MalformedAction):
        raise InvalidActionException(f"Malformed action: {action.error}")

    if not isinstance(action, SelectTargetAction):
        raise InvalidActionException(
            f"Expected select_target action, got {type(action).__name__}."
        )

    target: int | str = action.target
    if game_mode == "integer":
        if not isinstance(target, int):
            raise InvalidActionException(
                f"Target must be an integer in integer mode, got {type(target).__name__}."
            )
        if integer_min is None or integer_max is None:
            raise InvalidActionException(
                "integer_min and integer_max are required to validate integer targets."
            )
        if not integer_min <= target <= integer_max:
            raise InvalidActionException(
                f"Target {target} is outside allowed range "
                f"[{integer_min}, {integer_max}]."
            )
        return

    if game_mode in ("code", "gift"):
        if not isinstance(target, str) or not target.strip():
            raise InvalidActionException("Target cannot be empty.")
        return

    if game_mode in ("meeting", "meeting_two_day"):
        if not isinstance(target, str) or not target.strip():
            raise InvalidActionException("Target cannot be empty.")
        from ..modes.meeting import MEETING_SLOTS

        vocabulary = MEETING_SLOTS
        if target not in vocabulary:
            raise InvalidActionException(
                # Shown to agents; wording kept from the paper runs.
                f"Target {target!r} is not an allowed calendar slot."
            )
        return

    if game_mode == "coordinate":
        from ..modes.coordinate import parse_coordinate

        try:
            x, y = parse_coordinate(target)
        except (TypeError, ValueError) as exc:
            raise InvalidActionException(f"Invalid coordinate target: {exc}") from exc
        if integer_min is None or integer_max is None:
            raise InvalidActionException(
                "integer_min and integer_max are required to validate coordinate targets."
            )
        if not (integer_min <= x <= integer_max and integer_min <= y <= integer_max):
            raise InvalidActionException(
                f"Coordinate ({x},{y}) is outside allowed square "
                f"[{integer_min}, {integer_max}]^2."
            )
        return

    if game_mode == "reservation":
        from ..modes.reservation import parse_reservation

        try:
            parse_reservation(target)
        except (TypeError, ValueError) as exc:
            raise InvalidActionException(f"Invalid reservation target: {exc}") from exc
        return

    raise InvalidActionException(f"Unknown game_mode {game_mode!r}")
