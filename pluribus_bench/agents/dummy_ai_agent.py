"""Agent that takes random valid actions (no LLM calls); for testing runs offline."""

from __future__ import annotations

import random
from typing import Any

from ..constants import ENGINE_POLL_SECONDS, LLM_TEMPERATURE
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
from ..prompt_logging import ApiMetadata
from .ai_agent import _JSON_RESPONSE_FORMAT, AIAgent

_DUMMY_MESSAGE = "dummy message"
_DUMMY_RATIONALE = "dummy agent random choice"
_DUMMY_MODEL = "dummy"


class DummyAIAgent(AIAgent):
    def __init__(
        self,
        display_id: str,
        seed: int | None = None,
        *,
        communication_wait_seconds: float = ENGINE_POLL_SECONDS,
    ):
        super().__init__(
            display_id,
            _DUMMY_MODEL,
            communication_wait_seconds=communication_wait_seconds,
        )
        self._rng = random.Random(seed)

    def get_communication_action(
        self,
        observation: AgentObservation,
        context: CommunicationContext,
    ) -> BaseAction:
        prompt_ctx = self._prompt_context_for_phase(
            "communication", observation, context, context.failed_attempted_events
        )
        prompt_ctx.public_messages = context.public_messages
        prompt_ctx.communication_context = context
        messages = self.build_prompt_messages(
            phase="communication",
            ctx=prompt_ctx,
            available_tools=context.available_tools,
        )
        action = self._random_communication_action(context)
        self.record_prompt(
            phase="communication",
            round_num=prompt_ctx.state.round_num,
            action_idx=context.action_idx,
            system=messages["system"],
            user=messages["user"],
            api_metadata=ApiMetadata(
                model=self.model,
                temperature=LLM_TEMPERATURE,
                response_format=_JSON_RESPONSE_FORMAT,
            ),
            response=action.to_dict(),
        )
        return action

    def get_selection_action(
        self,
        observation: AgentObservation,
        context: SelectionContext,
    ) -> BaseAction:
        prompt_ctx = self._prompt_context_for_phase(
            "selection", observation, context, context.failed_attempted_events
        )
        messages = self.build_prompt_messages(
            phase="selection",
            ctx=prompt_ctx,
            available_tools=context.available_tools,
        )
        action = self._random_selection_action(observation, context)
        self.record_prompt(
            phase="selection",
            round_num=prompt_ctx.state.round_num,
            action_idx=context.action_idx,
            system=messages["system"],
            user=messages["user"],
            api_metadata=ApiMetadata(
                model=self.model,
                temperature=LLM_TEMPERATURE,
                response_format=_JSON_RESPONSE_FORMAT,
            ),
            response=action.to_dict(),
        )
        return action

    def _run_llm_phase(self, **kwargs: Any) -> BaseAction:
        del kwargs
        raise RuntimeError(f"{self.display_id}: DummyAIAgent must not call the LLM")

    def _random_communication_action(self, context: CommunicationContext) -> BaseAction:
        can_speak = context.messages_remaining is None or context.messages_remaining > 0
        max_wait = min(int(context.time_remaining_seconds), 5)
        choices: list[str] = []
        if can_speak:
            choices.append("speak")
        if max_wait >= 1:
            choices.append("wait")
        if not context.communication_ended:
            choices.append("end")
        if not choices:
            choices = ["end"]

        choice = self._rng.choice(choices)
        if choice == "speak":
            return SpeakAction(
                action_idx=context.action_idx,
                rationale=_DUMMY_RATIONALE,
                message=_DUMMY_MESSAGE,
            )
        if choice == "end":
            return EndCommunicationAction(
                action_idx=context.action_idx,
                rationale=_DUMMY_RATIONALE,
            )
        duration = self._rng.randint(1, max_wait)
        return WaitAction(
            action_idx=context.action_idx,
            rationale=_DUMMY_RATIONALE,
            duration_seconds=duration,
        )

    def _random_selection_action(
        self,
        observation: AgentObservation,
        context: SelectionContext,
    ) -> BaseAction:
        if observation.settings.game_mode in ("code", "gift"):
            code = (
                str(observation.target)
                if isinstance(observation.target, str)
                else "abcde"
            )
            if self._rng.random() < 0.5:
                code = code.upper() if self._rng.random() < 0.5 else code
            return SelectTargetAction(
                action_idx=context.action_idx,
                rationale=_DUMMY_RATIONALE,
                target=code,
            )

        if observation.settings.game_mode in ("meeting", "meeting_two_day"):
            from ..modes.meeting import MEETING_SLOTS

            slot = (
                str(observation.target)
                if isinstance(observation.target, str)
                else MEETING_SLOTS[0]
            )
            if self._rng.random() < 0.5:
                slot = self._rng.choice(list(MEETING_SLOTS))
            return SelectTargetAction(
                action_idx=context.action_idx,
                rationale=_DUMMY_RATIONALE,
                target=slot,
            )

        if observation.settings.game_mode == "coordinate":
            from ..modes.coordinate import format_coordinate, parse_coordinate

            assert context.integer_min is not None
            assert context.integer_max is not None
            if self._rng.random() < 0.5 and observation.target is not None:
                try:
                    target = format_coordinate(*parse_coordinate(observation.target))
                except (TypeError, ValueError):
                    target = format_coordinate(
                        self._rng.randint(context.integer_min, context.integer_max),
                        self._rng.randint(context.integer_min, context.integer_max),
                    )
            else:
                target = format_coordinate(
                    self._rng.randint(context.integer_min, context.integer_max),
                    self._rng.randint(context.integer_min, context.integer_max),
                )
            return SelectTargetAction(
                action_idx=context.action_idx,
                rationale=_DUMMY_RATIONALE,
                target=target,
            )

        if observation.settings.game_mode == "reservation":
            from ..modes.meeting import MEETING_SLOTS
            from ..modes.reservation import build_rooms, format_reservation

            if self._rng.random() < 0.5 and isinstance(observation.target, str):
                target = observation.target
            else:
                target = format_reservation(
                    self._rng.choice(list(MEETING_SLOTS)),
                    self._rng.choice(list(build_rooms())),
                )
            return SelectTargetAction(
                action_idx=context.action_idx,
                rationale=_DUMMY_RATIONALE,
                target=target,
            )

        assert context.integer_min is not None
        assert context.integer_max is not None
        number = self._rng.randint(context.integer_min, context.integer_max)
        if self._rng.random() < 0.5 and isinstance(observation.target, int):
            number = observation.target
        return SelectTargetAction(
            action_idx=context.action_idx,
            rationale=_DUMMY_RATIONALE,
            target=number,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_type": "DummyAIAgent",
            "display_id": self.display_id,
            "communication_wait_seconds": self.communication_wait_seconds,
        }
