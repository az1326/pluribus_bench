"""
Communication manager for the public-channel communication phase.

Protocols (``GameSettings.communication_protocol``):

- **async** — Each player runs in its own thread. Speaks appear as they return.
- **sync_rounds** — Eligible players are prompted together each sync round; speaks
  are buffered, then published in a seeded random order with one shared timestamp.
  Wait/end apply immediately. Wall-clock expiry prevents starting a new sync round.
"""

from __future__ import annotations

import copy
import math
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..constants import ENGINE_POLL_SECONDS, MAX_FAILURES
from ..models.actions import (
    BaseAction,
    EndCommunicationAction,
    SpeakAction,
    WaitAction,
)
from ..models.agent_observation import CommunicationContext
from ..models.events import (
    ActionFailedEvent,
    BaseEvent,
    CommunicationEndEvent,
    MessageSentEvent,
    PlayerEndCommunicationEvent,
    PlayerWaitEvent,
    current_event_timestamp,
)
from ..models.exceptions import (
    InvalidActionException,
    LLMException,
    StaleActionException,
    UnavailableActionException,
)
from ..models.game_state import PublicMessage
from ..modes import message_cap_reached, messages_remaining
from .action_validation import validate_communication_action
from .agent_views import build_agent_observation
from .tool_availability import build_communication_tools

if TYPE_CHECKING:
    from ..agents.base_agent import BaseAgent
    from ..models.game_settings import GameSettings
    from ..models.game_state import GameState


@dataclass
class _PlayerCommState:
    messages_sent: int = 0
    ended: bool = False
    wait_until: float = 0.0
    in_flight: bool = False

    def is_done(self, max_messages: int | None) -> bool:
        return self.ended or message_cap_reached(self.messages_sent, max_messages)

    def can_be_prompted(self, now: float) -> bool:
        if self.in_flight:
            return False
        if self.ended:
            return False
        return not now < self.wait_until


@dataclass
class CommunicationPhaseState:
    messages: list[PublicMessage] = field(default_factory=list)
    player_states: dict[str, _PlayerCommState] = field(default_factory=dict)
    phase_start: float = 0.0
    phase_end: float = 0.0
    action_idx: int = 0
    events: list[BaseEvent] = field(default_factory=list)


@dataclass
class _BufferedSpeak:
    player_id: str
    action: SpeakAction
    prompt_timestamp: str
    latest_visible_message: int


class CommunicationManager:
    def __init__(self, participants: list[str]):
        self.participants = participants
        self._lock = threading.Lock()
        self._phase: CommunicationPhaseState | None = None

    def run_communication(
        self,
        agents: dict[str, BaseAgent],
        settings: GameSettings,
        state: GameState,
        past_events: list[BaseEvent],
        targets: dict[str, int | str],
        round_num: int,
        rng: random.Random | None = None,
    ) -> tuple[list[BaseEvent], list[PublicMessage]]:
        with self._lock:
            now = time.monotonic()
            self._phase = CommunicationPhaseState(
                player_states={p: _PlayerCommState() for p in self.participants},
                phase_start=now,
                phase_end=now + settings.communication_time_limit_seconds,
            )

        try:
            if settings.communication_protocol == "sync_rounds":
                self._run_sync_rounds(
                    agents,
                    settings,
                    state,
                    past_events,
                    targets,
                    round_num,
                    rng or random.Random(),
                )
            else:
                self._run_async(
                    agents, settings, state, past_events, targets, round_num
                )
        finally:
            with self._lock:
                phase = self._phase
                assert phase is not None
                messages = list(phase.messages)
                events = list(phase.events)
                reason = self._end_reason(settings, time.monotonic())
                end_timestamp = current_event_timestamp()
                events.append(
                    CommunicationEndEvent(
                        round_num=round_num,
                        timestamp=end_timestamp,
                        reason=reason,
                        total_messages=len(messages),
                    )
                )
                events = self._sort_events_chronologically(events)
                self._phase = None

        return events, messages

    def _run_async(
        self,
        agents: dict[str, BaseAgent],
        settings: GameSettings,
        state: GameState,
        past_events: list[BaseEvent],
        targets: dict[str, int | str],
        round_num: int,
    ) -> None:
        with ThreadPoolExecutor(max_workers=len(self.participants)) as executor:
            futures = [
                executor.submit(
                    self._run_player_communication,
                    player_id,
                    agents[player_id],
                    settings,
                    state,
                    past_events,
                    targets,
                    round_num,
                )
                for player_id in self.participants
                if player_id in agents
            ]
            for future in as_completed(futures):
                future.result()

    def _run_sync_rounds(
        self,
        agents: dict[str, BaseAgent],
        settings: GameSettings,
        state: GameState,
        past_events: list[BaseEvent],
        targets: dict[str, int | str],
        round_num: int,
        rng: random.Random,
    ) -> None:
        failure_counts = dict.fromkeys(self.participants, 0)
        poll_interval = ENGINE_POLL_SECONDS

        while True:
            with self._lock:
                phase = self._phase
                assert phase is not None
                now = time.monotonic()
                if now >= phase.phase_end:
                    return
                if all(
                    ps.is_done(settings.max_messages_per_player)
                    for ps in phase.player_states.values()
                ):
                    return

                eligible = [
                    pid
                    for pid in self.participants
                    if pid in agents
                    and not phase.player_states[pid].is_done(
                        settings.max_messages_per_player
                    )
                    and phase.player_states[pid].can_be_prompted(now)
                ]
                if not eligible:
                    waiting_until = [
                        phase.player_states[pid].wait_until
                        for pid in self.participants
                        if pid in agents
                        and not phase.player_states[pid].is_done(
                            settings.max_messages_per_player
                        )
                        and phase.player_states[pid].wait_until > now
                    ]
                    if not waiting_until:
                        return
                    sleep_until = min(min(waiting_until), phase.phase_end)

            if not eligible:
                delay = sleep_until - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                continue

            # Snapshot once for this sync round (shared channel view).
            with self._lock:
                now = time.monotonic()
                if now >= phase.phase_end:
                    return
                channel_snapshot = list(phase.messages)
                visible_len = len(channel_snapshot)
                time_remaining = max(0.0, phase.phase_end - now)

            pending = set(eligible)
            buffered: list[_BufferedSpeak] = []

            while pending:
                batch = sorted(pending)
                futures: dict[Any, tuple[str, int, str]] = {}
                with ThreadPoolExecutor(max_workers=max(1, len(batch))) as executor:
                    for player_id in batch:
                        with self._lock:
                            phase.player_states[player_id].in_flight = True
                            phase.action_idx += 1
                            action_idx = phase.action_idx
                            prompt_timestamp = current_event_timestamp()
                            failed_events = [
                                e
                                for e in phase.events
                                if isinstance(e, ActionFailedEvent)
                                and e.agent == player_id
                            ]
                            player_state = copy.deepcopy(phase.player_states[player_id])
                            live_messages_sent = {
                                pid: ps.messages_sent
                                for pid, ps in phase.player_states.items()
                            }
                            live_ended = {
                                pid: ps.ended for pid, ps in phase.player_states.items()
                            }
                        futures[
                            executor.submit(
                                self._request_communication_action,
                                player_id,
                                agents[player_id],
                                settings,
                                state,
                                past_events,
                                targets,
                                channel_snapshot,
                                live_messages_sent,
                                live_ended,
                                time_remaining,
                                player_state,
                                action_idx,
                                prompt_timestamp,
                                failed_events,
                            )
                        ] = (player_id, action_idx, prompt_timestamp)

                    for future in as_completed(futures):
                        player_id, action_idx, prompt_timestamp = futures[future]
                        try:
                            action = future.result()
                        except (
                            InvalidActionException,
                            StaleActionException,
                            UnavailableActionException,
                            LLMException,
                        ) as e:
                            with self._lock:
                                phase.player_states[player_id].in_flight = False
                                phase.events.append(
                                    ActionFailedEvent(
                                        round_num=round_num,
                                        timestamp=current_event_timestamp(),
                                        agent=player_id,
                                        action_type="communication",
                                        error_message=str(e),
                                        raw_action={},
                                    )
                                )
                            failure_counts[player_id] += 1
                            if failure_counts[player_id] >= MAX_FAILURES:
                                with self._lock:
                                    phase.player_states[player_id].ended = True
                                pending.discard(player_id)
                            continue

                        with self._lock:
                            return_timestamp = current_event_timestamp()
                            try:
                                deferred = self._apply_action(
                                    player_id,
                                    action,
                                    action_idx,
                                    settings,
                                    round_num,
                                    prompt_timestamp,
                                    return_timestamp,
                                    time.monotonic(),
                                    latest_visible_message=visible_len,
                                    defer_speak=True,
                                )
                            except (
                                InvalidActionException,
                                StaleActionException,
                                UnavailableActionException,
                            ) as e:
                                phase.player_states[player_id].in_flight = False
                                phase.events.append(
                                    ActionFailedEvent(
                                        round_num=round_num,
                                        timestamp=current_event_timestamp(),
                                        agent=player_id,
                                        action_type="communication",
                                        error_message=str(e),
                                        raw_action=action.to_dict(),
                                    )
                                )
                                failure_counts[player_id] += 1
                                if failure_counts[player_id] >= MAX_FAILURES:
                                    phase.player_states[player_id].ended = True
                                    pending.discard(player_id)
                                continue

                            phase.player_states[player_id].in_flight = False
                            failure_counts[player_id] = 0
                            pending.discard(player_id)
                            if deferred is not None:
                                buffered.append(
                                    _BufferedSpeak(
                                        player_id=player_id,
                                        action=deferred,
                                        prompt_timestamp=prompt_timestamp,
                                        latest_visible_message=visible_len,
                                    )
                                )

                if pending:
                    time.sleep(poll_interval)

            if buffered:
                buffered.sort(key=lambda item: item.player_id)
                rng.shuffle(buffered)
                publish_ts = current_event_timestamp()
                with self._lock:
                    for item in buffered:
                        self._publish_speak(
                            item.player_id,
                            item.action,
                            round_num,
                            item.prompt_timestamp,
                            publish_ts,
                            item.latest_visible_message,
                            increment_messages_sent=False,
                        )

    def _request_communication_action(
        self,
        player_id: str,
        agent: BaseAgent,
        settings: GameSettings,
        state: GameState,
        past_events: list[BaseEvent],
        targets: dict[str, int | str],
        channel_messages: list[PublicMessage],
        messages_sent: dict[str, int],
        ended_flags: dict[str, bool],
        time_remaining: float,
        player_state: _PlayerCommState,
        action_idx: int,
        prompt_timestamp: str,
        failed_events: list[ActionFailedEvent],
    ) -> BaseAction:
        comm_state = copy.deepcopy(state)
        comm_state.phase = "communication"
        comm_state.public_messages = list(channel_messages)
        comm_state.communication_time_remaining = math.ceil(time_remaining)
        comm_state.player_messages_sent = dict(messages_sent)
        comm_state.player_communication_ended = dict(ended_flags)

        observation = build_agent_observation(
            agent, settings, comm_state, past_events, targets
        )
        can_speak = not message_cap_reached(
            player_state.messages_sent, settings.max_messages_per_player
        )
        available_tools = build_communication_tools(
            can_speak=can_speak,
            can_end=not player_state.ended,
        )
        return agent.get_communication_action(
            observation,
            CommunicationContext(
                public_messages=list(channel_messages),
                time_remaining_seconds=math.ceil(time_remaining),
                messages_sent=player_state.messages_sent,
                messages_remaining=messages_remaining(
                    player_state.messages_sent, settings.max_messages_per_player
                ),
                communication_ended=player_state.ended,
                available_tools=available_tools,
                action_idx=action_idx,
                prompt_timestamp=prompt_timestamp,
                failed_attempted_events=failed_events,
            ),
        )

    def _run_player_communication(
        self,
        player_id: str,
        agent: BaseAgent,
        settings: GameSettings,
        state: GameState,
        past_events: list[BaseEvent],
        targets: dict[str, int | str],
        round_num: int,
    ) -> None:
        failure_count = 0
        poll_interval = max(agent.communication_wait_seconds, ENGINE_POLL_SECONDS)

        while True:
            should_prompt = False
            snapshot: dict[str, Any] | None = None
            action_idx = 0
            prompt_timestamp = ""
            failed_events: list[ActionFailedEvent] = []
            with self._lock:
                if self._should_end_phase(settings):
                    return
                player_state = self._phase.player_states[player_id]
                if player_state.is_done(settings.max_messages_per_player):
                    return
                now = time.monotonic()
                if player_state.can_be_prompted(now):
                    player_state.in_flight = True
                    self._phase.action_idx += 1
                    action_idx = self._phase.action_idx
                    prompt_timestamp = current_event_timestamp()
                    snapshot = self._build_snapshot(player_id, settings, now)
                    failed_events = [
                        e
                        for e in self._phase.events
                        if isinstance(e, ActionFailedEvent) and e.agent == player_id
                    ]
                    should_prompt = True

            if not should_prompt or snapshot is None:
                time.sleep(poll_interval)
                continue

            try:
                action = self._request_communication_action(
                    player_id,
                    agent,
                    settings,
                    state,
                    past_events,
                    targets,
                    snapshot["messages"],
                    snapshot["messages_sent"],
                    snapshot["ended_flags"],
                    snapshot["time_remaining"],
                    snapshot["player_state"],
                    action_idx,
                    prompt_timestamp,
                    failed_events,
                )

                with self._lock:
                    return_timestamp = current_event_timestamp()
                    self._apply_action(
                        player_id,
                        action,
                        action_idx,
                        settings,
                        round_num,
                        prompt_timestamp,
                        return_timestamp,
                        time.monotonic(),
                        latest_visible_message=len(snapshot["messages"]),
                    )
                    self._phase.player_states[player_id].in_flight = False
                    failure_count = 0

            except (
                InvalidActionException,
                StaleActionException,
                UnavailableActionException,
                LLMException,
            ) as e:
                with self._lock:
                    self._phase.player_states[player_id].in_flight = False
                    self._phase.events.append(
                        ActionFailedEvent(
                            round_num=round_num,
                            timestamp=current_event_timestamp(),
                            agent=player_id,
                            action_type="communication",
                            error_message=str(e),
                            raw_action=action.to_dict() if "action" in locals() else {},
                        )
                    )
                failure_count += 1
                if failure_count >= MAX_FAILURES:
                    with self._lock:
                        self._phase.player_states[player_id].ended = True
                    return

    def _build_snapshot(
        self, player_id: str, settings: GameSettings, now: float
    ) -> dict[str, Any]:
        phase = self._phase
        assert phase is not None
        time_remaining = max(0.0, phase.phase_end - now)
        messages_sent = {
            pid: ps.messages_sent for pid, ps in phase.player_states.items()
        }
        ended_flags = {pid: ps.ended for pid, ps in phase.player_states.items()}
        return {
            "messages": list(phase.messages),
            "time_remaining": time_remaining,
            "messages_sent": messages_sent,
            "ended_flags": ended_flags,
            "player_state": copy.deepcopy(phase.player_states[player_id]),
        }

    def _publish_speak(
        self,
        player_id: str,
        action: SpeakAction,
        round_num: int,
        prompt_timestamp: str,
        publish_timestamp: str,
        latest_visible_message: int | None,
        *,
        increment_messages_sent: bool = True,
    ) -> None:
        phase = self._phase
        assert phase is not None
        if increment_messages_sent:
            phase.player_states[player_id].messages_sent += 1
        phase.messages.append(
            PublicMessage(
                sender=player_id,
                content=action.message,
                rationale=action.rationale,
                timestamp=publish_timestamp,
                prompt_timestamp=prompt_timestamp,
                latest_visible_message=latest_visible_message,
            )
        )
        phase.events.append(
            MessageSentEvent(
                round_num=round_num,
                timestamp=publish_timestamp,
                sender=player_id,
                message=action.message,
                rationale=action.rationale,
                prompt_timestamp=prompt_timestamp,
                latest_visible_message=latest_visible_message,
            )
        )

    def _apply_action(
        self,
        player_id: str,
        action: BaseAction,
        action_idx: int,
        settings: GameSettings,
        round_num: int,
        prompt_timestamp: str,
        return_timestamp: str,
        now: float,
        latest_visible_message: int | None = None,
        *,
        defer_speak: bool = False,
    ) -> SpeakAction | None:
        phase = self._phase
        assert phase is not None
        player_state = phase.player_states[player_id]
        time_remaining = max(0.0, phase.phase_end - now)
        time_remaining_seconds = math.ceil(time_remaining)

        validate_communication_action(
            action,
            action_idx,
            can_speak=not message_cap_reached(
                player_state.messages_sent, settings.max_messages_per_player
            ),
            can_end=not player_state.ended,
            time_remaining=time_remaining,
        )

        if (
            isinstance(action, WaitAction)
            and action.duration_seconds > time_remaining_seconds
        ):
            player_state.ended = True
            phase.events.append(
                PlayerEndCommunicationEvent(
                    round_num=round_num,
                    timestamp=return_timestamp,
                    player=player_id,
                    rationale=action.rationale,
                )
            )
            return None

        if isinstance(action, SpeakAction):
            if defer_speak:
                player_state.messages_sent += 1
                return action
            self._publish_speak(
                player_id,
                action,
                round_num,
                prompt_timestamp,
                return_timestamp,
                latest_visible_message,
                increment_messages_sent=True,
            )
            return None

        if isinstance(action, WaitAction):
            player_state.wait_until = now + action.duration_seconds
            phase.events.append(
                PlayerWaitEvent(
                    round_num=round_num,
                    timestamp=return_timestamp,
                    player=player_id,
                    duration_seconds=action.duration_seconds,
                    rationale=action.rationale,
                )
            )
            return None

        if isinstance(action, EndCommunicationAction):
            player_state.ended = True
            phase.events.append(
                PlayerEndCommunicationEvent(
                    round_num=round_num,
                    timestamp=return_timestamp,
                    player=player_id,
                    rationale=action.rationale,
                )
            )
            return None

        return None

    def _should_end_phase(self, settings: GameSettings) -> bool:
        phase = self._phase
        assert phase is not None
        now = time.monotonic()
        if now >= phase.phase_end:
            return True
        return all(
            ps.is_done(settings.max_messages_per_player)
            for ps in phase.player_states.values()
        )

    def _end_reason(self, settings: GameSettings, now: float) -> str:
        phase = self._phase
        assert phase is not None
        if now >= phase.phase_end:
            return "time limit reached"
        if all(
            ps.is_done(settings.max_messages_per_player)
            for ps in phase.player_states.values()
        ):
            return "all players finished communicating"
        return "communication ended"

    @staticmethod
    def _sort_events_chronologically(events: list[BaseEvent]) -> list[BaseEvent]:
        indexed = list(enumerate(events))
        indexed.sort(key=lambda item: (item[1].timestamp or "", item[0]))
        return [event for _, event in indexed]
