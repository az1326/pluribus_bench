"""Assemble user prompts from agent observation + section formatters.

``user_prompt`` owns wording; this module owns game-state → values and
section order for each phase.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..models.agent_observation import (
    AgentObservation,
    CommunicationContext,
    SelectionContext,
)
from ..models.events import (
    ActionFailedEvent,
    BaseEvent,
    CommunicationEndEvent,
    MessageSentEvent,
    RoundStartEvent,
    RoundSummaryEvent,
)
from ..models.game_state import PublicMessage
from ..modes import format_max_messages, get_mode
from .pack import PromptPack
from .user_prompt import (
    COMMUNICATION_TASK,
    COMMUNICATION_TASK_SYNC,
    format_communication_status,
    format_instructions,
    format_public_channel,
    format_round_history,
    format_round_summary,
    format_selection_task,
    format_target_section,
    format_tools_list,
)


@dataclass
class AgentPromptContext:
    pack: PromptPack
    observation: AgentObservation
    failure_events: list[BaseEvent] = field(default_factory=list)
    public_messages: list[PublicMessage] = field(default_factory=list)
    communication_context: CommunicationContext | None = None
    selection_context: SelectionContext | None = None

    @property
    def settings(self):
        return self.observation.settings

    @property
    def state(self):
        return self.observation.state

    @property
    def past_events(self) -> list[BaseEvent]:
        return self.observation.past_events

    @property
    def viewer_id(self) -> str:
        return self.pack.agent_name

    @property
    def target_type(self) -> str:
        return get_mode(self.settings.game_mode).value_noun

    def user_message_communication(self, available_tools: list[dict[str, Any]]) -> str:
        ctx = self.communication_context
        assert ctx is not None
        sections = [
            self._round_history_section(),
            format_target_section(
                target_type=self.target_type,
                target_value=self.observation.target,
            ),
            self._current_state_section(),
            self._public_channel_section(ctx.public_messages),
            self._communication_status_section(ctx),
            (
                COMMUNICATION_TASK_SYNC
                if self.observation.settings.communication_protocol == "sync_rounds"
                else COMMUNICATION_TASK
            ),
            self._instructions_section(available_tools),
        ]
        return self._join_sections(sections)

    def user_message_selection(self, available_tools: list[dict[str, Any]]) -> str:
        sections = [
            self._round_history_section(include_current_communication=True),
            format_target_section(
                target_type=self.target_type,
                target_value=self.observation.target,
            ),
            self._current_state_section(),
            format_selection_task(target_type=self.target_type),
            self._instructions_section(available_tools),
        ]
        return self._join_sections(sections)

    def _join_sections(self, parts: list[str]) -> str:
        return "\n\n".join(p for p in parts if p)

    def _current_state_section(self) -> str:
        lines = [
            "## Current Game State",
            f"- Round: {self.state.round_num}",
            f"- Phase: {self.state.phase}",
        ]
        current_time = self._current_time()
        if current_time:
            lines.append(f"- Current time: {current_time}")
        lines.append(
            f"- Participants: {', '.join(self._you_label(p) for p in self.state.participants)}"
        )
        return "\n".join(lines)

    def _current_time(self) -> str | None:
        if self.communication_context is not None:
            return self.communication_context.prompt_timestamp
        if self.selection_context is not None:
            return self.selection_context.prompt_timestamp
        return None

    def _public_channel_section(self, messages: list[PublicMessage]) -> str:
        if not messages:
            body = "No messages yet."
        else:
            lines = []
            for msg in messages:
                sender = self._you_label(msg.sender)
                lines.append(f"[{msg.timestamp}] {sender}: {msg.content}")
            body = "\n".join(lines)
        return format_public_channel(messages_body=body)

    def _communication_status_section(self, ctx: CommunicationContext) -> str:
        remaining = (
            "unlimited"
            if ctx.messages_remaining is None
            else str(ctx.messages_remaining)
        )
        return format_communication_status(
            messages_sent=ctx.messages_sent,
            max_messages=format_max_messages(self.settings.max_messages_per_player),
            messages_remaining=remaining,
            time_remaining=int(ctx.time_remaining_seconds),
            ended=ctx.communication_ended,
        )

    def _round_history_section(
        self, *, include_current_communication: bool = False
    ) -> str:
        if not self.past_events:
            return ""
        rounds: dict[int, dict[str, list[BaseEvent]]] = {}
        current_round = 0
        for event in self.past_events:
            if isinstance(event, RoundStartEvent):
                current_round = event.round_num
                rounds.setdefault(current_round, {"events": []})
            elif current_round:
                rounds.setdefault(current_round, {"events": []})["events"].append(event)

        summaries = []
        for round_num in sorted(rounds.keys()):
            if round_num == self.state.round_num and not include_current_communication:
                continue
            events = rounds[round_num]["events"]
            block = self._format_round_summary(round_num, events)
            if block:
                summaries.append(block)

        if not summaries:
            return ""
        return format_round_history(round_summaries="\n\n".join(summaries))

    def _format_round_summary(
        self,
        round_num: int,
        events: list[BaseEvent],
    ) -> str:
        round_start = next((e for e in events if isinstance(e, RoundStartEvent)), None)
        round_ts = (
            round_start.timestamp if round_start and round_start.timestamp else ""
        )

        comm_lines = []
        comm_events = [
            e
            for e in events
            if isinstance(e, (MessageSentEvent, CommunicationEndEvent))
        ]
        comm_events.sort(key=lambda e: (e.timestamp or "", events.index(e)))
        for event in comm_events:
            comm_lines.append(event.format_for_agent(self.viewer_id))

        summary_event = next(
            (e for e in events if isinstance(e, RoundSummaryEvent)), None
        )
        selection_line = self._format_selection_summary(summary_event)

        header = f"### Round {round_num}"
        if round_ts:
            header += f" [{round_ts}]"

        return format_round_summary(
            round_header=header,
            communication="\n".join(comm_lines) if comm_lines else "No messages.",
            selection=selection_line,
        )

    def _format_selection_summary(
        self,
        summary_event: RoundSummaryEvent | None,
    ) -> str:
        if summary_event is None:
            return "No selection summary yet."

        ts_prefix = f"[{summary_event.timestamp}] " if summary_event.timestamp else ""
        own_selection = summary_event.selections.get(self.viewer_id)
        round_counts = Counter(summary_event.selections.values())
        if round_counts:
            counts = ", ".join(
                f"{value!r}: {count} {'time' if count == 1 else 'times'}"
                for value, count in sorted(
                    round_counts.items(),
                    key=lambda item: (str(type(item[0]).__name__), str(item[0])),
                )
            )
            selections_line = f"  Selections: {counts}"
        else:
            selections_line = "  Selections: none"

        lines = [
            f"{ts_prefix}Selection summary:",
            selections_line,
            f"  You selected: {own_selection if own_selection is not None else 'unknown'}",
        ]
        if summary_event.consensus_reached:
            lines.append(f"  Consensus reached on {summary_event.consensus_value!r}.")
        else:
            lines.append("  No consensus this round.")
        return "\n".join(lines)

    def _instructions_section(self, available_tools: list[dict[str, Any]]) -> str:
        return format_instructions(
            failures_text=self._format_failures(self.failure_events),
            tools_list=format_tools_list(available_tools),
        )

    def _format_failures(self, events: list[BaseEvent]) -> str:
        texts = []
        for event in events:
            if isinstance(event, ActionFailedEvent) and event.agent == self.viewer_id:
                text = event.format_for_agent(self.viewer_id)
                if text:
                    texts.append(text)
        return "\n\n".join(texts)

    def _you_label(self, name: str) -> str:
        if name == self.viewer_id:
            return f"{name} (you)"
        return name
