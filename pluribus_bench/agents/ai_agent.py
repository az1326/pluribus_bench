"""AI Agent that uses LLMs for PluribusBench decisions."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..constants import LLM_AGENT_POLL_SECONDS, LLM_TEMPERATURE
from ..llm import call_llm_json
from ..models.actions import BaseAction, action_from_dict
from ..models.agent_observation import (
    AgentObservation,
    CommunicationContext,
    SelectionContext,
)
from ..models.events import BaseEvent
from ..models.game_settings import GameSettings
from ..prompt_logging import ApiMetadata, PromptRecorder
from ..prompts.context import AgentPromptContext
from ..prompts.pack import Phase, PromptPack
from .base_agent import BaseAgent

DecisionContext = CommunicationContext | SelectionContext
_JSON_RESPONSE_FORMAT = {"type": "json_object"}


class AIAgent(BaseAgent):
    def __init__(
        self,
        display_id: str,
        model: str,
        *,
        communication_wait_seconds: float = LLM_AGENT_POLL_SECONDS,
        system_overlay: str | None = None,
    ):
        super().__init__(
            display_id, communication_wait_seconds=communication_wait_seconds
        )
        self.model = model
        # Per-seat overlay path; when set, overrides GameSettings.system_overlay.
        self.system_overlay = system_overlay
        self.prompt_logging_enabled = False
        self.prompt_recorder: PromptRecorder | None = None
        self._prompt_pack: PromptPack | None = None
        self._prompt_pack_settings: GameSettings | None = None

    def enable_prompt_logging(self, directory: str) -> None:
        self.prompt_logging_enabled = True
        self.prompt_recorder = PromptRecorder(auto_flush_dir=directory)

    def record_prompt(
        self,
        *,
        phase: str,
        round_num: int,
        action_idx: int,
        system: str,
        user: str,
        api_metadata: ApiMetadata | None = None,
        response: Any | None = None,
    ) -> None:
        if not self.prompt_logging_enabled or self.prompt_recorder is None:
            return
        self.prompt_recorder.record(
            agent_id=self.display_id,
            phase=phase,
            round_num=round_num,
            action_idx=action_idx,
            system=system,
            user=user,
            api_metadata=api_metadata,
            response=response,
        )

    def get_communication_action(
        self,
        observation: AgentObservation,
        context: CommunicationContext,
    ) -> BaseAction:
        prompt_ctx = self._prompt_context_for_phase(
            "communication", observation, context, context.failed_attempted_events
        )
        return self._run_llm_phase(
            phase="communication",
            ctx=prompt_ctx,
            available_tools=context.available_tools,
            action_idx=context.action_idx,
        )

    def get_selection_action(
        self,
        observation: AgentObservation,
        context: SelectionContext,
    ) -> BaseAction:
        prompt_ctx = self._prompt_context_for_phase(
            "selection", observation, context, context.failed_attempted_events
        )
        return self._run_llm_phase(
            phase="selection",
            ctx=prompt_ctx,
            available_tools=context.available_tools,
            action_idx=context.action_idx,
        )

    def _effective_settings(self, settings: GameSettings) -> GameSettings:
        if self.system_overlay:
            return replace(settings, system_overlay=self.system_overlay)
        return settings

    def _prompt_pack_for(self, settings: GameSettings) -> PromptPack:
        effective = self._effective_settings(settings)
        if self._prompt_pack is None or self._prompt_pack_settings != effective:
            self._prompt_pack = PromptPack.create(self.display_id, effective)
            self._prompt_pack_settings = effective
        return self._prompt_pack

    def _run_llm_phase(
        self,
        *,
        phase: Phase,
        ctx: AgentPromptContext,
        available_tools: list[dict[str, Any]],
        action_idx: int,
    ) -> BaseAction:
        messages = self.build_prompt_messages(
            phase=phase, ctx=ctx, available_tools=available_tools
        )
        response = call_llm_json(
            model=self.model,
            messages=[
                {"role": "system", "content": messages["system"]},
                {"role": "user", "content": messages["user"]},
            ],
            temperature=LLM_TEMPERATURE,
        )
        self.record_prompt(
            phase=phase,
            round_num=ctx.state.round_num,
            action_idx=action_idx,
            system=messages["system"],
            user=messages["user"],
            api_metadata=ApiMetadata(
                model=self.model,
                temperature=LLM_TEMPERATURE,
                response_format=_JSON_RESPONSE_FORMAT,
            ),
            response=response,
        )
        response["action_idx"] = action_idx
        return action_from_dict(response)

    def build_prompt_messages(
        self,
        *,
        phase: Phase,
        ctx: AgentPromptContext,
        available_tools: list[dict[str, Any]],
    ) -> dict[str, str]:
        pack = ctx.pack
        system = pack.format_system(num_participants=len(ctx.state.participants))
        if phase == "communication":
            user = ctx.user_message_communication(available_tools)
        else:
            user = ctx.user_message_selection(available_tools)
        return {"phase": phase, "system": system, "user": user}

    def _prompt_context_for_phase(
        self,
        phase: Phase,
        observation: AgentObservation,
        context: DecisionContext,
        failed_attempted_events: list[BaseEvent],
    ) -> AgentPromptContext:
        prompt_ctx = AgentPromptContext(
            pack=self._prompt_pack_for(observation.settings),
            observation=observation,
            failure_events=list(failed_attempted_events),
        )
        if phase == "communication":
            assert isinstance(context, CommunicationContext)
            prompt_ctx.public_messages = context.public_messages
            prompt_ctx.communication_context = context
        elif phase == "selection":
            assert isinstance(context, SelectionContext)
            prompt_ctx.selection_context = context
        return prompt_ctx

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "agent_type": "AIAgent",
            "display_id": self.display_id,
            "model": self.model,
            "communication_wait_seconds": self.communication_wait_seconds,
        }
        if self.system_overlay:
            data["system_overlay"] = self.system_overlay
        return data
