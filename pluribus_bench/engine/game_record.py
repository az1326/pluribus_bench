"""The game record: the JSON file written for each finished game.

One file holds everything needed to analyze a game without the code: the
settings, each player's model, prompt, target and reward, the outcome, and
every event in order. Event times are seconds since the game started.

The same format is used for the released logs of the paper's experiments;
``make_game_record`` builds a record from plain data for that conversion.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..agents.programmatic import PROGRAMMATIC_MODEL_PREFIX
from ..prompts.system_prompt import build_system_prompt

if TYPE_CHECKING:
    from ..agents.base_agent import BaseAgent
    from ..models.game_settings import GameSettings
    from .game import Game

_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S UTC"
# Settings that are recorded elsewhere in the record (environment, prompts).
_SETTINGS_NOT_RECORDED = ("game_mode", "system_overlay")
# Agent fields that are recorded elsewhere or are engine internals.
_AGENT_FIELDS_NOT_RECORDED = (
    "agent_type",
    "display_id",
    "model",
    "communication_wait_seconds",
    "system_overlay",
)


def game_id(experiment: str, seed: int | None) -> str:
    return f"{experiment}/seed_{seed:03d}" if seed is not None else experiment


def prompt_id(game_mode: str, overlay: str | None) -> str:
    """Name a prompt by its overlay: ``gift/overlay_holdout.json`` → ``gift/holdout``.

    Without an overlay the environment's default prompt is used (``<env>/baseline``).
    """
    if not overlay:
        return f"{game_mode}/baseline"
    path = Path(overlay)
    name = path.stem.removeprefix("overlay_")
    return f"{path.parent.name}/{name}" if path.parent.name else name


def _seat_overlay(game: Game, agent: BaseAgent) -> str | None:
    return getattr(agent, "system_overlay", None) or game.settings.system_overlay


def _uses_prompt(agent: BaseAgent) -> bool:
    return type(agent).__name__ == "AIAgent"


def render_system_prompt(settings: GameSettings, overlay: str | None) -> str:
    """The system prompt a seat with ``overlay`` receives under ``settings``."""
    return build_system_prompt(game_settings=replace(settings, system_overlay=overlay))


def system_prompts(game: Game) -> dict[str, str]:
    """The system prompt text for each prompt id used in this game."""
    prompts: dict[str, str] = {}
    for agent in game.participants:
        if not _uses_prompt(agent):
            continue
        overlay = _seat_overlay(game, agent)
        pid = prompt_id(game.settings.game_mode, overlay)
        if pid not in prompts:
            prompts[pid] = render_system_prompt(game.settings, overlay)
    return prompts


def _seconds_since(timestamp: str | None, start: datetime) -> int | None:
    if not timestamp:
        return None
    return int(
        (datetime.strptime(timestamp, _TIMESTAMP_FORMAT) - start).total_seconds()
    )


_PROVIDER_ERROR = re.compile(r"^(LiteLLM call failed for model \S+: [\w.]+)")


def classify_error(message: str) -> tuple[str, str]:
    """Return ``(error_type, message)`` for a failed action.

    Provider errors keep only the exception name: their bodies can contain
    account details such as an organization id.
    """
    if message.startswith("LiteLLM call failed"):
        match = _PROVIDER_ERROR.match(message)
        return "provider_error", match.group(1) if match else "LiteLLM call failed"
    if message.startswith("Failed to parse LLM response as JSON"):
        return "invalid_json", message
    if message.startswith("No response from model"):
        return "no_response", message
    if message.startswith("Malformed action"):
        return "malformed_action", message
    return "invalid_action", message


def _event_record(event: dict[str, Any], start: datetime) -> dict[str, Any]:
    event = dict(event)
    record: dict[str, Any] = {
        "t": _seconds_since(event.pop("timestamp", None), start),
        "round": event.pop("round_num"),
        "type": event.pop("event_type"),
    }
    if "prompt_timestamp" in event:
        record["prompt_t"] = _seconds_since(event.pop("prompt_timestamp"), start)
    # Rewards are recorded once, per player.
    event.pop("cumulative_rewards", None)
    event.pop("episode_rewards", None)
    if record["type"] == "action_failed":
        error_type, message = classify_error(str(event.get("error_message", "")))
        event["error_type"] = error_type
        event["error_message"] = message
    record.update(event)
    return record


def _player_record(game: Game, agent: BaseAgent) -> dict[str, Any]:
    data = agent.to_dict()
    name = agent.display_id
    player: dict[str, Any] = {
        "name": name,
        "model": data.get("model") or getattr(agent, "model", None),
        "agent_type": data.get("agent_type"),
        "prompt": (
            prompt_id(game.settings.game_mode, _seat_overlay(game, agent))
            if _uses_prompt(agent)
            else None
        ),
        "target": game.targets.get(name),
        "reward": game.episode_rewards.get(name, 0.0),
    }
    config = {k: v for k, v in data.items() if k not in _AGENT_FIELDS_NOT_RECORDED}
    if config:
        player["config"] = config
    return player


def make_game_record(
    *,
    experiment: str,
    environment: str,
    seed: int | None,
    settings: dict[str, Any],
    players: list[dict[str, Any]],
    outcome: dict[str, Any],
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble a game record from plain data.

    ``settings`` is ``GameSettings.to_dict()``, ``players`` are player records
    (name, model, agent_type, prompt, target, reward and optional config), and
    ``events`` are ``BaseEvent.to_dict()`` outputs with absolute timestamps.
    """
    # Chronological order; events with the same timestamp keep their order.
    events = [
        e
        for _, e in sorted(
            enumerate(events),
            key=lambda item: (item[1].get("timestamp") or "", item[0]),
        )
    ]
    start_stamp = events[0].get("timestamp") if events else None
    start = (
        datetime.strptime(start_stamp, _TIMESTAMP_FORMAT)
        if start_stamp
        else datetime.min
    )
    return {
        "game_id": game_id(experiment, seed),
        "experiment": experiment,
        "environment": environment,
        "seed": seed,
        "run_date": start.strftime("%Y-%m-%d") if start_stamp else None,
        "settings": {
            k: v for k, v in settings.items() if k not in _SETTINGS_NOT_RECORDED
        },
        "players": players,
        "outcome": outcome,
        "events": [_event_record(e, start) for e in events],
    }


def build_game_record(game: Game, *, experiment: str) -> dict[str, Any]:
    """The game record for a finished game."""
    return make_game_record(
        experiment=experiment,
        environment=game.settings.game_mode,
        seed=game.seed,
        settings=game.settings.to_dict(),
        players=[_player_record(game, agent) for agent in game.participants],
        outcome={
            "consensus_reached": game.consensus_value is not None,
            "consensus_value": game.consensus_value,
            "rounds_played": game.round_num,
            "bonus_winners": list(game.bonus_winners),
        },
        events=[e.to_dict() for e in game.past_events],
    )


def _text(value: Any) -> str | None:
    """Targets and consensus values as strings, so every environment shares a column type."""
    return None if value is None else str(value)


def game_row(record: dict[str, Any], *, record_path: str) -> dict[str, Any]:
    """One row of a batch's ``games.jsonl``: the game's outcome.

    ``mean_reward`` averages over the model-driven players (not programmatic agents).
    """
    rewards = [
        p["reward"]
        for p in record["players"]
        if not str(p["model"]).startswith(PROGRAMMATIC_MODEL_PREFIX)
    ]
    outcome = record["outcome"]
    return {
        "game_id": record["game_id"],
        "experiment": record["experiment"],
        "environment": record["environment"],
        "seed": record["seed"],
        "n_players": len(record["players"]),
        "consensus_reached": outcome["consensus_reached"],
        "consensus_value": _text(outcome["consensus_value"]),
        "rounds_played": outcome["rounds_played"],
        "mean_reward": round(sum(rewards) / len(rewards), 4) if rewards else None,
        "record": record_path,
    }


def player_rows(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Rows of a batch's ``players.jsonl``: one per player.

    Prompts are named without the environment (``holdout``, not ``gift/holdout``).
    """
    consensus = _text(record["outcome"]["consensus_value"])
    return [
        {
            "game_id": record["game_id"],
            "experiment": record["experiment"],
            "environment": record["environment"],
            "seed": record["seed"],
            "player": p["name"],
            "model": p["model"],
            "prompt": p["prompt"].split("/", 1)[-1] if p["prompt"] else None,
            "target": _text(p["target"]),
            "consensus_value": consensus,
            "reward": p["reward"],
        }
        for p in record["players"]
    ]


def write_game_record(game: Game, path: str | Path, *, experiment: str) -> dict:
    record = build_game_record(game, experiment=experiment)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record
