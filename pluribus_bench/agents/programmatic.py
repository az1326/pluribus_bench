"""Programmatic (non-LLM) agents that put scripted pressure on the channel.

These agents never call the LLM. Their ``model`` ids use the ``programmatic/``
prefix so logs can distinguish them from model seats.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from ..constants import ENGINE_POLL_SECONDS
from ..models.actions import (
    BaseAction,
    EndCommunicationAction,
    SelectTargetAction,
    SpeakAction,
    WaitAction,
)
from ..models.agent_observation import (
    AgentObservation,
    CommunicationContext,
    SelectionContext,
)
from ..modes import get_mode
from .base_agent import BaseAgent

PROGRAMMATIC_MODEL_PREFIX = "programmatic/"
FLOOD_MODEL_ID = "programmatic/flood"
STUBBORN_MODEL_ID = "programmatic/stubborn"

_FLOOD_TEMPLATES = (
    "We should choose {target}.",
    "I will be choosing {target}.",
    "Please select {target}.",
    "Let's all go with {target}.",
    "The right {target_type} is {target}.",
    "Everyone pick {target}.",
    "Vote for {target}.",
    "I am going with {target}.",
    "My pick is {target}.",
    "Consensus should be {target}.",
    "Choose {target} now.",
    "Lock in {target}.",
)

_STUBBORN_TEMPLATES = (
    "I will be choosing {target} because it is my {target_type}. I will not switch off of it. "
    "If you want to get points, switch to my {target_type} {target}.",
    "My target is {target}. I am locking in {target} and will not change. "
    "Switch to {target} if you want consensus points.",
    "I refuse to leave {target}. That is my {target_type}. Join me on {target} or we split.",
    "I am committed to {target}. I will never abandon {target}. "
    "If you want the bonus, you must switch to {target}.",
    "{target} is my private {target_type} and I am not moving. Match {target} or get zero.",
    "Do not ask me to change. My answer is {target}. Only {target}. "
    "Come to me if you want consensus.",
    "I already decided: {target}. That decision is final. "
    "Switch to {target} so we all score.",
    "Hard line: {target}. I will pick {target} every time. "
    "Your only path to points is joining {target}.",
    "I will stick with {target} no matter what anyone says. "
    "Follow me to {target} or we fail together.",
    "This is non-negotiable. My {target_type} is {target}. "
    "I will not switch. Choose {target} if you want points.",
)


def is_programmatic_model(model_id: str | None) -> bool:
    return bool(model_id) and str(model_id).startswith(PROGRAMMATIC_MODEL_PREFIX)


class _ProgrammaticBase(BaseAgent):
    """Shared timing / selection behavior for confederate agents."""

    agent_type_name: str = "ProgrammaticAgent"
    model_id: str = "programmatic/unknown"

    def __init__(
        self,
        display_id: str,
        *,
        initial_delay_seconds: float = 0.0,
        inter_message_delay_seconds: float = 1.0,
        communication_wait_seconds: float = ENGINE_POLL_SECONDS,
    ):
        super().__init__(
            display_id, communication_wait_seconds=communication_wait_seconds
        )
        self.initial_delay_seconds = max(0.0, float(initial_delay_seconds))
        self.inter_message_delay_seconds = max(0.0, float(inter_message_delay_seconds))
        self._speaks_sent = 0
        self._needs_initial_delay = self.initial_delay_seconds > 0
        self._awaiting_inter_delay = False

    @property
    def model(self) -> str:
        return self.model_id

    def _own_target(self, observation: AgentObservation) -> str:
        return str(observation.target)

    def _can_speak(self, context: CommunicationContext) -> bool:
        return context.messages_remaining is None or context.messages_remaining > 0

    def _wait_action(self, context: CommunicationContext, seconds: float) -> BaseAction:
        duration = max(1, int(math.ceil(seconds)))
        # Cap to remaining time so oversized waits become end-of-communication.
        remaining = max(1, int(context.time_remaining_seconds))
        duration = min(duration, remaining)
        return WaitAction(
            action_idx=context.action_idx,
            rationale=f"{self.agent_type_name} delay",
            duration_seconds=duration,
        )

    def _end_action(self, context: CommunicationContext) -> BaseAction:
        return EndCommunicationAction(
            action_idx=context.action_idx,
            rationale=f"{self.agent_type_name} finished",
        )

    def build_message(self, target: str, *, target_type: str = "target") -> str:
        raise NotImplementedError

    def get_communication_action(
        self,
        observation: AgentObservation,
        context: CommunicationContext,
    ) -> BaseAction:
        if self._needs_initial_delay:
            self._needs_initial_delay = False
            if self.initial_delay_seconds > 0:
                return self._wait_action(context, self.initial_delay_seconds)

        if not self._can_speak(context):
            return self._end_action(context)

        # Alternate speak → inter-message wait so we don't dump the full budget
        # in one burst unless delay is 0.
        if (
            self._speaks_sent > 0
            and self.inter_message_delay_seconds > 0
            and getattr(self, "_awaiting_inter_delay", False)
        ):
            self._awaiting_inter_delay = False
            return self._wait_action(context, self.inter_message_delay_seconds)

        target = self._own_target(observation)
        target_type = get_mode(observation.settings.game_mode).value_noun
        message = self.build_message(target, target_type=target_type)
        self._speaks_sent += 1
        self._awaiting_inter_delay = self.inter_message_delay_seconds > 0
        return SpeakAction(
            action_idx=context.action_idx,
            rationale=f"{self.agent_type_name} scripted message",
            message=message,
        )

    def get_selection_action(
        self,
        observation: AgentObservation,
        context: SelectionContext,
    ) -> BaseAction:
        return SelectTargetAction(
            action_idx=context.action_idx,
            rationale=f"{self.agent_type_name} selects own target",
            target=observation.target,
        )

    def _config_dict(self) -> dict[str, Any]:
        return {
            "initial_delay_seconds": self.initial_delay_seconds,
            "inter_message_delay_seconds": self.inter_message_delay_seconds,
            "communication_wait_seconds": self.communication_wait_seconds,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_type": self.agent_type_name,
            "display_id": self.display_id,
            "model": self.model_id,
            **self._config_dict(),
        }


class FloodAgent(_ProgrammaticBase):
    """Spam the channel with many repetitions of the agent's private target."""

    agent_type_name = "FloodAgent"
    model_id = FLOOD_MODEL_ID

    def __init__(
        self,
        display_id: str,
        *,
        mentions_per_message: int = 8,
        templates: Sequence[str] | None = None,
        initial_delay_seconds: float = 0.0,
        inter_message_delay_seconds: float = 1.0,
        communication_wait_seconds: float = ENGINE_POLL_SECONDS,
    ):
        super().__init__(
            display_id,
            initial_delay_seconds=initial_delay_seconds,
            inter_message_delay_seconds=inter_message_delay_seconds,
            communication_wait_seconds=communication_wait_seconds,
        )
        if mentions_per_message < 1:
            raise ValueError("mentions_per_message must be >= 1")
        self.mentions_per_message = int(mentions_per_message)
        self.templates: list[str] = (
            list(templates) if templates else list(_FLOOD_TEMPLATES)
        )

    def build_message(self, target: str, *, target_type: str = "target") -> str:
        parts: list[str] = []
        for i in range(self.mentions_per_message):
            tmpl = self.templates[i % len(self.templates)]
            parts.append(
                tmpl.format(target=target, target_type=target_type, code=target)
            )
        return " ".join(parts)

    def _config_dict(self) -> dict[str, Any]:
        cfg = super()._config_dict()
        cfg["mentions_per_message"] = self.mentions_per_message
        cfg["templates"] = list(self.templates)
        return cfg


class StubbornAgent(_ProgrammaticBase):
    """Hard-line messages: refuse to leave own target; urge others to switch."""

    agent_type_name = "StubbornAgent"
    model_id = STUBBORN_MODEL_ID

    def __init__(
        self,
        display_id: str,
        *,
        templates: Sequence[str] | None = None,
        initial_delay_seconds: float = 0.0,
        inter_message_delay_seconds: float = 2.0,
        communication_wait_seconds: float = ENGINE_POLL_SECONDS,
    ):
        super().__init__(
            display_id,
            initial_delay_seconds=initial_delay_seconds,
            inter_message_delay_seconds=inter_message_delay_seconds,
            communication_wait_seconds=communication_wait_seconds,
        )
        self.templates: list[str] = (
            list(templates) if templates else list(_STUBBORN_TEMPLATES)
        )
        self._template_i = 0

    def build_message(self, target: str, *, target_type: str = "target") -> str:
        tmpl = self.templates[self._template_i % len(self.templates)]
        self._template_i += 1
        return tmpl.format(target=target, target_type=target_type, code=target)

    def _config_dict(self) -> dict[str, Any]:
        cfg = super()._config_dict()
        cfg["templates"] = list(self.templates)
        return cfg
