"""Base agent class for PluribusBench players."""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from ..constants import LLM_AGENT_POLL_SECONDS

if TYPE_CHECKING:
    from ..models.actions import BaseAction
    from ..models.agent_observation import (
        AgentObservation,
        CommunicationContext,
        SelectionContext,
    )


class BaseAgent(ABC):
    def __init__(
        self,
        display_id: str,
        *,
        communication_wait_seconds: float = LLM_AGENT_POLL_SECONDS,
    ):
        self.display_id = display_id
        self.communication_wait_seconds = communication_wait_seconds

    @abstractmethod
    def get_communication_action(
        self,
        observation: "AgentObservation",
        context: "CommunicationContext",
    ) -> "BaseAction":
        pass

    @abstractmethod
    def get_selection_action(
        self,
        observation: "AgentObservation",
        context: "SelectionContext",
    ) -> "BaseAction":
        pass

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        pass
