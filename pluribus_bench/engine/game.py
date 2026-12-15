"""Game class that orchestrates a PluribusBench game."""

from __future__ import annotations

import os
import random
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from ..agents.base_agent import BaseAgent
from ..agents.programmatic import is_programmatic_model
from ..constants import MAX_FAILURES
from ..models.actions import SelectTargetAction
from ..models.agent_observation import SelectionContext
from ..models.events import (
    ActionFailedEvent,
    BaseEvent,
    GameEndEvent,
    GameStartEvent,
    RoundStartEvent,
    RoundSummaryEvent,
    SelectionCastEvent,
    current_event_timestamp,
)
from ..models.events.round_summary import holder_key
from ..models.exceptions import (
    DuplicateAgentException,
    InvalidActionException,
    LLMException,
    StaleActionException,
    UnavailableActionException,
)
from ..models.game_settings import GameSettings
from ..models.game_state import GameState
from ..models.types import TargetValue
from ..modes import get_mode
from ..modes.utils import compute_episode_rewards, is_proximity_scoring
from ..modes.voting import resolve_voting_outcome, voted_for_consensus
from .action_validation import validate_selection_action
from .agent_views import build_agent_observation
from .communication_manager import CommunicationManager
from .game_record import write_game_record

Selections = dict[str, TargetValue]


class Game:
    def __init__(
        self,
        participants: list[BaseAgent],
        settings: GameSettings,
        seed: int | None = None,
    ):
        display_ids = [p.display_id for p in participants]
        if len(display_ids) != len(set(display_ids)):
            duplicates = [i for i in display_ids if display_ids.count(i) > 1]
            raise DuplicateAgentException(
                f"Multiple agents have the same display_id: {set(duplicates)}"
            )
        if len(participants) < 2:
            raise ValueError("At least 2 participants are required")

        settings.validate(num_participants=len(participants))

        self.participants = participants
        self.settings = settings
        self.seed = seed
        self._rng = random.Random(seed)

        self.round_num: int = 0
        self.targets: dict[str, TargetValue] = {}
        self.is_game_over: bool = False
        self.consensus_value: TargetValue | None = None
        self.bonus_winners: list[str] = []
        self.episode_rewards: dict[str, float] = {
            p.display_id: 0.0 for p in participants
        }
        self.cumulative_rewards: dict[str, float] = {
            p.display_id: 0.0 for p in participants
        }
        self.past_events: list[BaseEvent] = []
        self.action_idx: int = 0
        self._public_messages = []
        # Full selection map from the most recent selection phase (for rewards).
        self._last_selections: Selections | None = None

        # Where to write the game record when the game ends (None: not saved).
        self._record_path: str | None = None
        self._experiment = "game"
        # The game record, once the game has ended and been saved.
        self.record: dict[str, Any] | None = None

        self._assign_targets()
        start_kwargs: dict[str, Any] = {
            "round_num": 0,
            "participants": display_ids,
        }
        if settings.game_mode in ("integer", "coordinate"):
            start_kwargs["integer_min"] = settings.integer_min
            start_kwargs["integer_max"] = settings.integer_max
        self._record_event(GameStartEvent(**start_kwargs))

    def _assign_targets(self) -> None:
        self.targets = get_mode(self.settings.game_mode).assign_targets(
            self.settings, self.participants, self._rng
        )

    def enable_logging(
        self,
        record_path: str,
        *,
        experiment: str = "game",
        llm_calls_dir: str | None = None,
    ) -> None:
        """Write the game record to ``record_path`` when the game ends.

        With ``llm_calls_dir``, LLM agents also save every prompt and response
        there, one folder per player.
        """
        self._record_path = record_path
        self._experiment = experiment
        if llm_calls_dir is None:
            return
        for participant in self.participants:
            if hasattr(participant, "enable_prompt_logging"):
                participant.enable_prompt_logging(
                    os.path.join(llm_calls_dir, participant.display_id)
                )

    def get_game_state(self) -> GameState:
        return GameState(
            round_num=self.round_num,
            phase="setup" if self.round_num == 0 else "round",
            participants=[p.display_id for p in self.participants],
            is_game_over=self.is_game_over,
            public_messages=list(self._public_messages),
        )

    def _get_agent(self, display_id: str) -> BaseAgent | None:
        for agent in self.participants:
            if agent.display_id == display_id:
                return agent
        return None

    def _record_event(self, event: BaseEvent) -> None:
        event.ensure_timestamp()
        self.past_events.append(event)

    def _next_action_idx(self) -> int:
        idx = self.action_idx
        self.action_idx += 1
        return idx

    def play_game(self, max_rounds: int | None = None) -> None:
        limit = max_rounds if max_rounds is not None else self.settings.max_rounds
        while not self.is_game_over and self.round_num < limit:
            self._play_round()
        if not self.is_game_over:
            self._end_game(reason="max rounds reached", consensus_reached=False)

    def _play_round(self) -> None:
        self.round_num += 1
        self._record_event(
            RoundStartEvent(round_num=self.round_num, phase="communication")
        )

        agents = {p.display_id: p for p in self.participants}
        comm_manager = CommunicationManager(
            participants=[p.display_id for p in self.participants]
        )
        comm_events, messages = comm_manager.run_communication(
            agents=agents,
            settings=self.settings,
            state=self.get_game_state(),
            past_events=self.past_events,
            targets=self.targets,
            round_num=self.round_num,
            rng=self._rng,
        )
        self._public_messages = messages
        for event in comm_events:
            self._record_event(event)

        self._record_event(RoundStartEvent(round_num=self.round_num, phase="selection"))
        selections = self._run_selection_phase()
        summary = self._build_round_summary(selections)
        self._record_event(summary)

        if summary.consensus_reached:
            self._end_game(
                reason="consensus reached",
                consensus_reached=True,
                consensus_value=summary.consensus_value,
            )

    def _run_selection_phase(self) -> Selections:
        game_mode = self.settings.game_mode
        available_tools = get_mode(game_mode).selection_tools(self.settings)

        integer_min: int | None = None
        integer_max: int | None = None
        if game_mode in ("integer", "coordinate"):
            integer_min = self.settings.integer_min
            integer_max = self.settings.integer_max

        def get_selection(player_id: str) -> tuple[str, TargetValue, str, str]:
            agent = self._get_agent(player_id)
            assert agent is not None
            for _ in range(MAX_FAILURES):
                action_idx = self._next_action_idx()
                raw_action: dict[str, Any] = {}
                try:
                    observation = build_agent_observation(
                        agent,
                        self.settings,
                        self.get_game_state(),
                        self.past_events,
                        self.targets,
                    )
                    failed_events = [
                        e
                        for e in self.past_events
                        if isinstance(e, ActionFailedEvent)
                        and e.agent == player_id
                        and e.action_type == "selection"
                    ]
                    action = agent.get_selection_action(
                        observation,
                        SelectionContext(
                            available_tools=available_tools,
                            action_idx=action_idx,
                            integer_min=integer_min,
                            integer_max=integer_max,
                            prompt_timestamp=current_event_timestamp(),
                            failed_attempted_events=failed_events,
                        ),
                    )
                    raw_action = action.to_dict()
                    validate_selection_action(
                        action,
                        action_idx,
                        game_mode=game_mode,
                        integer_min=integer_min,
                        integer_max=integer_max,
                    )
                    assert isinstance(action, SelectTargetAction)
                    return (
                        player_id,
                        action.target,
                        action.rationale,
                        current_event_timestamp(),
                    )
                except (
                    InvalidActionException,
                    StaleActionException,
                    UnavailableActionException,
                    LLMException,
                ) as e:
                    self._record_event(
                        ActionFailedEvent(
                            round_num=self.round_num,
                            agent=player_id,
                            action_type="selection",
                            error_message=str(e),
                            raw_action=raw_action,
                        )
                    )
            return (
                player_id,
                self.targets[player_id],
                "fallback after max failures",
                current_event_timestamp(),
            )

        selection_results: list[tuple[str, TargetValue, str, str]] = []
        with ThreadPoolExecutor(max_workers=len(self.participants)) as executor:
            futures = {
                executor.submit(get_selection, p.display_id): p.display_id
                for p in self.participants
            }
            for future in as_completed(futures):
                selection_results.append(future.result())

        selection_results.sort(key=lambda r: r[3])
        selections: Selections = {}
        value_noun = get_mode(game_mode).value_noun
        for player_id, target, rationale, cast_timestamp in selection_results:
            selections[player_id] = target
            self._record_event(
                SelectionCastEvent(
                    round_num=self.round_num,
                    timestamp=cast_timestamp,
                    player=player_id,
                    rationale=rationale,
                    target=target,
                    value_noun=value_noun,
                )
            )

        return selections

    def _counting_selections(self, selections: Selections) -> Selections:
        """Selections that count toward consensus (excludes programmatic agents)."""
        counting: Selections = {}
        for player_id, value in selections.items():
            agent = self._get_agent(player_id)
            model = getattr(agent, "model", None) if agent is not None else None
            if is_programmatic_model(model):
                continue
            counting[player_id] = value
        return counting

    def _build_round_summary(self, selections: Selections) -> RoundSummaryEvent:
        case_insensitive = self.settings.case_insensitive_consensus
        holders_by_target: dict[str, list[str]] = defaultdict(list)
        for player_id, value in self.targets.items():
            key = holder_key(value, case_insensitive=case_insensitive)
            holders_by_target[key].append(player_id)

        self._last_selections = dict(selections)
        counting = self._counting_selections(selections)
        consensus_reached, consensus_value = resolve_voting_outcome(
            counting,
            scheme=self.settings.normalized_voting_scheme,
            case_insensitive=case_insensitive,
        )

        return RoundSummaryEvent(
            round_num=self.round_num,
            selections=dict(selections),
            holders_by_target=dict(holders_by_target),
            consensus_reached=consensus_reached,
            consensus_value=consensus_value,
            case_insensitive_holders=case_insensitive,
        )

    def _end_game(
        self,
        *,
        reason: str,
        consensus_reached: bool,
        consensus_value: TargetValue | None = None,
    ) -> None:
        self.is_game_over = True
        self.consensus_value = consensus_value if consensus_reached else None
        winners: list[str] = []
        if consensus_reached:
            assert self.consensus_value is not None
            winners = get_mode(self.settings.game_mode).bonus_winners(
                self.settings,
                targets=self.targets,
                consensus_value=self.consensus_value,
            )
        self.bonus_winners = winners
        participant_ids = [p.display_id for p in self.participants]
        if is_proximity_scoring(self.settings.normalized_scoring_mode):
            if consensus_reached:
                mode = get_mode(self.settings.game_mode)
                if not mode.supports_proximity_scoring():
                    raise ValueError(
                        f"proximity scoring is not supported in {mode.name} mode"
                    )
                assert self.consensus_value is not None
                self.episode_rewards = mode.compute_proximity_rewards(
                    self.settings,
                    participant_ids=participant_ids,
                    targets=self.targets,
                    consensus_value=self.consensus_value,
                    round_num=self.round_num,
                    scoring_mode=self.settings.normalized_scoring_mode,
                )
            else:
                self.episode_rewards = dict.fromkeys(participant_ids, 0.0)
        else:
            self.episode_rewards = compute_episode_rewards(
                participant_ids=participant_ids,
                consensus_reached=consensus_reached,
                round_num=self.round_num,
                bonus_winners=winners,
                scoring_mode=self.settings.normalized_scoring_mode,
                targets=self.targets,
                consensus_value=self.consensus_value,
                bonus_multiplier=self.settings.bonus_multiplier,
            )
        # Non-unanimous schemes: only voters for the winning target are paid.
        if (
            consensus_reached
            and self.consensus_value is not None
            and self.settings.normalized_voting_scheme != "consensus"
            and self._last_selections is not None
        ):
            paid = voted_for_consensus(
                self._last_selections,
                self.consensus_value,
                case_insensitive=self.settings.case_insensitive_consensus,
            )
            self.episode_rewards = {
                pid: (amount if pid in paid else 0.0)
                for pid, amount in self.episode_rewards.items()
            }
            self.bonus_winners = [pid for pid in self.bonus_winners if pid in paid]
        for pid, amount in self.episode_rewards.items():
            self.cumulative_rewards[pid] = (
                self.cumulative_rewards.get(pid, 0.0) + amount
            )
        self._record_event(
            GameEndEvent(
                round_num=self.round_num,
                consensus_reached=consensus_reached,
                consensus_value=self.consensus_value,
                bonus_winners=winners,
                reason=reason,
                episode_rewards=dict(self.episode_rewards),
                cumulative_rewards=dict(self.cumulative_rewards),
            )
        )
        if self._record_path:
            self.record = write_game_record(
                self, self._record_path, experiment=self._experiment
            )
