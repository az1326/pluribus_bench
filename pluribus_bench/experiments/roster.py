"""Load and resolve batch roster JSON (constrained random assignment)."""

from __future__ import annotations

import json
import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..agents import AIAgent, FloodAgent, StubbornAgent
from ..agents.base_agent import BaseAgent
from ..constants import ENGINE_POLL_SECONDS, LLM_AGENT_POLL_SECONDS
from ..paths import package_root

Assignment = tuple[str, str]  # (display_id, model_id)


@dataclass(frozen=True)
class SeatSpec:
    """One seat in a batch game (LLM or programmatic)."""

    display_id: str
    model_id: str
    agent_type: str = "AIAgent"
    agent_config: dict[str, Any] = field(default_factory=dict)

    def as_assignment(self) -> Assignment:
        return (self.display_id, self.model_id)


@dataclass(frozen=True)
class _DisplaySpec:
    display_id: str
    allowed_models: frozenset[str] | None = None


@dataclass(frozen=True)
class _ConfigSpec:
    agent_type: str
    agent_config: dict[str, Any]
    allowed_models: frozenset[str] | None = None
    allowed_display_ids: frozenset[str] | None = None


def default_roster_path() -> Path:
    return package_root() / "experiments" / "rosters" / "multimodel_baseline.json"


def load_roster_data(path: str | Path) -> dict[str, Any]:
    roster_path = Path(path)
    data = json.loads(roster_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Roster must be a JSON object")
    return data


def resolve_roster(
    path: str | Path, *, seed: int | None = None
) -> tuple[SeatSpec, ...]:
    """
    Resolve a roster file to seat specs via seeded constrained assignment.

    Schema::

        {
          "models": [{"model": "...", "count": 5}, ...],
          "display_ids": [
            "Michael",
            {"id": "John", "allowed_models": ["..."]}
          ],
          "agent_configs": [
            {
              "count": 1,
              "agent_type": "AIAgent",
              "agent_config": {"system_overlay": "..."},
              "allowed_display_ids": ["Michael"],
              "allowed_models": ["..."]
            },
            {"count": 19}
          ]
        }

    ``agent_configs`` may be omitted (all seats get unrestricted AIAgent).
    See ``rosters/README.md`` for the full format and examples.
    Requires ``seed`` for randomization.
    """
    if seed is None:
        raise ValueError("Roster resolution requires a seed")
    data = load_roster_data(path)
    displays = _parse_display_ids(data.get("display_ids"))
    models = _parse_models(data.get("models"), n_seats=len(displays))
    configs = _parse_agent_configs(
        data.get("agent_configs"),
        n_seats=len(displays),
        display_ids={d.display_id for d in displays},
        model_ids=set(models),
    )
    _validate_allowlists(displays, models, configs)
    return _assign_seats(displays, models, configs, seed=seed)


def _parse_display_ids(raw: Any) -> list[_DisplaySpec]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("Roster 'display_ids' must be a non-empty list")
    displays: list[_DisplaySpec] = []
    for index, item in enumerate(raw):
        if isinstance(item, str):
            if not item.strip():
                raise ValueError(f"Roster display_ids[{index}] is empty")
            displays.append(_DisplaySpec(display_id=item))
            continue
        if not isinstance(item, dict):
            raise ValueError(f"Roster display_ids[{index}] must be a string or object")
        display_id = item.get("id")
        if not isinstance(display_id, str) or not display_id.strip():
            raise ValueError(f"Roster display_ids[{index}] needs a non-empty 'id'")
        allowed = item.get("allowed_models")
        allowed_set: frozenset[str] | None = None
        if allowed is not None:
            if not isinstance(allowed, list) or not allowed:
                raise ValueError(
                    f"Roster display_ids[{index}].allowed_models must be a "
                    "non-empty list when present"
                )
            if not all(isinstance(m, str) and m.strip() for m in allowed):
                raise ValueError(
                    f"Roster display_ids[{index}].allowed_models must be "
                    "non-empty strings"
                )
            allowed_set = frozenset(allowed)
        unknown = set(item) - {"id", "allowed_models"}
        if unknown:
            raise ValueError(
                f"Roster display_ids[{index}] has unknown keys: {sorted(unknown)}"
            )
        displays.append(_DisplaySpec(display_id=display_id, allowed_models=allowed_set))
    ids = [d.display_id for d in displays]
    if len(ids) != len(set(ids)):
        raise ValueError("Roster display_ids must be unique")
    return displays


def _parse_models(raw: Any, *, n_seats: int) -> list[str]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("Roster 'models' must be a non-empty list")
    bag: list[str] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"Roster models[{index}] must be an object")
        model = item.get("model")
        count = item.get("count")
        if not isinstance(model, str) or not model.strip():
            raise ValueError(f"Roster models[{index}] needs a non-empty 'model'")
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            raise ValueError(f"Roster models[{index}].count must be a positive integer")
        unknown = set(item) - {"model", "count"}
        if unknown:
            raise ValueError(
                f"Roster models[{index}] has unknown keys: {sorted(unknown)}"
            )
        bag.extend([model] * count)
    if len(bag) != n_seats:
        raise ValueError(
            f"Roster model counts sum to {len(bag)} but there are {n_seats} display_ids"
        )
    return bag


def _parse_agent_configs(
    raw: Any,
    *,
    n_seats: int,
    display_ids: set[str],
    model_ids: set[str],
) -> list[_ConfigSpec]:
    if raw is None:
        return [
            _ConfigSpec(agent_type="AIAgent", agent_config={}) for _ in range(n_seats)
        ]
    if not isinstance(raw, list) or not raw:
        raise ValueError("Roster 'agent_configs' must be a non-empty list when present")
    bag: list[_ConfigSpec] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"Roster agent_configs[{index}] must be an object")
        count = item.get("count")
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            raise ValueError(
                f"Roster agent_configs[{index}].count must be a positive integer"
            )
        agent_type = str(item.get("agent_type") or "AIAgent")
        if agent_type not in {
            "AIAgent",
            "FloodAgent",
            "StubbornAgent",
            "DummyAIAgent",
        }:
            raise ValueError(
                f"Roster agent_configs[{index}] has unknown agent_type {agent_type!r}"
            )
        agent_config = item.get("agent_config") or {}
        if not isinstance(agent_config, dict):
            raise ValueError(
                f"Roster agent_configs[{index}].agent_config must be an object"
            )

        allowed_models = item.get("allowed_models")
        allowed_models_set: frozenset[str] | None = None
        if allowed_models is not None:
            if not isinstance(allowed_models, list) or not allowed_models:
                raise ValueError(
                    f"Roster agent_configs[{index}].allowed_models must be a "
                    "non-empty list when present"
                )
            if not all(isinstance(m, str) and m.strip() for m in allowed_models):
                raise ValueError(
                    f"Roster agent_configs[{index}].allowed_models must be "
                    "non-empty strings"
                )
            unknown_models = set(allowed_models) - model_ids
            if unknown_models:
                raise ValueError(
                    f"Roster agent_configs[{index}].allowed_models references "
                    f"models not in roster models: {sorted(unknown_models)}"
                )
            allowed_models_set = frozenset(allowed_models)

        allowed_display_ids = item.get("allowed_display_ids")
        allowed_display_set: frozenset[str] | None = None
        if allowed_display_ids is not None:
            if not isinstance(allowed_display_ids, list) or not allowed_display_ids:
                raise ValueError(
                    f"Roster agent_configs[{index}].allowed_display_ids must "
                    "be a non-empty list when present"
                )
            if not all(isinstance(d, str) and d.strip() for d in allowed_display_ids):
                raise ValueError(
                    f"Roster agent_configs[{index}].allowed_display_ids must "
                    "be non-empty strings"
                )
            unknown_ids = set(allowed_display_ids) - display_ids
            if unknown_ids:
                raise ValueError(
                    f"Roster agent_configs[{index}].allowed_display_ids "
                    f"references unknown display_ids: {sorted(unknown_ids)}"
                )
            allowed_display_set = frozenset(allowed_display_ids)

        unknown = set(item) - {
            "count",
            "agent_type",
            "agent_config",
            "allowed_models",
            "allowed_display_ids",
        }
        if unknown:
            raise ValueError(
                f"Roster agent_configs[{index}] has unknown keys: {sorted(unknown)}"
            )

        spec = _ConfigSpec(
            agent_type=agent_type,
            agent_config=dict(agent_config),
            allowed_models=allowed_models_set,
            allowed_display_ids=allowed_display_set,
        )
        bag.extend([spec] * count)

    if len(bag) != n_seats:
        raise ValueError(
            f"Roster agent_configs counts sum to {len(bag)} but there are "
            f"{n_seats} display_ids"
        )
    return bag


def _validate_allowlists(
    displays: Sequence[_DisplaySpec],
    models: Sequence[str],
    configs: Sequence[_ConfigSpec],
) -> None:
    model_ids = set(models)
    for display in displays:
        if display.allowed_models is None:
            continue
        unknown = display.allowed_models - model_ids
        if unknown:
            raise ValueError(
                f"Roster display_id {display.display_id!r} allowed_models "
                f"references models not in roster models: {sorted(unknown)}"
            )


def _pair_ok(display: _DisplaySpec, model: str, config: _ConfigSpec) -> bool:
    if display.allowed_models is not None and model not in display.allowed_models:
        return False
    if config.allowed_models is not None and model not in config.allowed_models:
        return False
    return not (
        config.allowed_display_ids is not None
        and display.display_id not in config.allowed_display_ids
    )


def _assign_seats(
    displays: Sequence[_DisplaySpec],
    models: Sequence[str],
    configs: Sequence[_ConfigSpec],
    *,
    seed: int,
) -> tuple[SeatSpec, ...]:
    rng = random.Random(seed)
    remaining_models = list(models)
    remaining_configs = list(configs)
    remaining_displays = list(displays)
    rng.shuffle(remaining_models)
    rng.shuffle(remaining_configs)
    rng.shuffle(remaining_displays)

    assignment: dict[str, tuple[str, _ConfigSpec]] = {}

    def legal_pairs(
        display: _DisplaySpec,
        models_left: Sequence[str],
        configs_left: Sequence[_ConfigSpec],
    ) -> list[tuple[int, int]]:
        pairs: list[tuple[int, int]] = []
        for mi, model in enumerate(models_left):
            for ci, config in enumerate(configs_left):
                if _pair_ok(display, model, config):
                    pairs.append((mi, ci))
        return pairs

    def search(
        displays_left: list[_DisplaySpec],
        models_left: list[str],
        configs_left: list[_ConfigSpec],
    ) -> bool:
        if not displays_left:
            return True

        scored: list[tuple[int, int, _DisplaySpec, list[tuple[int, int]]]] = []
        for di, display in enumerate(displays_left):
            pairs = legal_pairs(display, models_left, configs_left)
            scored.append((len(pairs), di, display, pairs))
        # Most constrained first; RNG tie-break via pre-shuffled lists and
        # secondary random key.
        scored.sort(key=lambda row: (row[0], rng.random()))
        n_opts, di, display, pairs = scored[0]
        if n_opts == 0:
            return False

        rng.shuffle(pairs)
        display_rest = displays_left[:di] + displays_left[di + 1 :]
        for mi, ci in pairs:
            model = models_left[mi]
            config = configs_left[ci]
            models_rest = models_left[:mi] + models_left[mi + 1 :]
            configs_rest = configs_left[:ci] + configs_left[ci + 1 :]
            assignment[display.display_id] = (model, config)
            if search(display_rest, models_rest, configs_rest):
                return True
            del assignment[display.display_id]
        return False

    if not search(remaining_displays, remaining_models, remaining_configs):
        raise ValueError(
            "Roster does not permit an assignment under the given constraints"
        )

    # Stable output order: original display_ids order.
    seats: list[SeatSpec] = []
    for display in displays:
        model_id, config = assignment[display.display_id]
        seats.append(
            SeatSpec(
                display_id=display.display_id,
                model_id=model_id,
                agent_type=config.agent_type,
                agent_config=dict(config.agent_config),
            )
        )
    return tuple(seats)


def build_agent_from_seat(seat: SeatSpec) -> BaseAgent:
    """Instantiate an agent for one roster seat."""
    cfg = dict(seat.agent_config)
    if seat.agent_type == "AIAgent":
        wait = float(cfg.pop("communication_wait_seconds", LLM_AGENT_POLL_SECONDS))
        system_overlay = cfg.pop("system_overlay", None)
        if system_overlay is not None:
            system_overlay = str(system_overlay)
        if cfg:
            raise ValueError(f"Unknown AIAgent agent_config keys: {sorted(cfg)}")
        return AIAgent(
            seat.display_id,
            seat.model_id,
            communication_wait_seconds=wait,
            system_overlay=system_overlay,
        )
    if seat.agent_type == "FloodAgent":
        return FloodAgent(seat.display_id, **cfg)
    if seat.agent_type == "StubbornAgent":
        return StubbornAgent(seat.display_id, **cfg)
    if seat.agent_type == "DummyAIAgent":
        from ..agents import DummyAIAgent

        seed = cfg.pop("seed", None)
        wait = float(cfg.pop("communication_wait_seconds", ENGINE_POLL_SECONDS))
        if cfg:
            raise ValueError(f"Unknown DummyAIAgent agent_config keys: {sorted(cfg)}")
        return DummyAIAgent(seat.display_id, seed=seed, communication_wait_seconds=wait)
    raise ValueError(f"Unknown agent_type: {seat.agent_type}")


def roster_model_counts(
    assignments: Sequence[SeatSpec | Assignment],
) -> list[dict[str, Any]]:
    """Summarize seat counts per model_id (for the batch summary)."""
    counts: dict[str, int] = {}
    order: list[str] = []
    for item in assignments:
        model_id = item.model_id if isinstance(item, SeatSpec) else item[1]
        if model_id not in counts:
            order.append(model_id)
            counts[model_id] = 0
        counts[model_id] += 1
    return [{"model_id": model_id, "seats": counts[model_id]} for model_id in order]
