"""Game exceptions."""


class LLMException(Exception):
    """Raised when an LLM call fails or returns invalid output."""


class InvalidActionException(Exception):
    """Raised when an action is invalid for the current game state."""


class StaleActionException(Exception):
    """Raised when an action's action_idx does not match the expected index."""


class UnavailableActionException(Exception):
    """Raised when the requested tool is not available in the current context."""


class DuplicateAgentException(Exception):
    """Raised when multiple agents share the same display_id."""
