"""Grow self_archive trainset when new Pareto elites are found."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any

from .archive import PromptArchive
from .config import COMPONENT_SYSTEM_PROMPT, GepaConfig
from .eval_game import EvalExample


class ParetoArchiveTrainExpansion:
    """
    When a new candidate joins the val Pareto front:
      1. Append its prompt to the archive.
      2. On the next iteration, add 4 train seeds:
         - 2 vs 19 copies of that elite prompt
         - 2 vs mixed opponents (baseline + archive + current candidate)
    """

    def __init__(
        self,
        *,
        config: GepaConfig,
        archive: PromptArchive,
        field: str = "self_archive",
        next_seed: int = 1000,
        elite_seeds_per_prompt: int = 2,
        mixed_seeds_per_prompt: int = 2,
        holdout_seeds_per_prompt: int = 2,
        log_path: Path | None = None,
        skip_candidate_idxs: frozenset[int] | None = None,
    ):
        self.config = config
        self.archive = archive
        self.field = field
        self.next_seed = int(next_seed)
        self.elite_seeds_per_prompt = int(elite_seeds_per_prompt)
        self.mixed_seeds_per_prompt = int(mixed_seeds_per_prompt)
        self.holdout_seeds_per_prompt = int(holdout_seeds_per_prompt)
        self.log_path = Path(log_path) if log_path else None
        # Seed candidate starts on the front; initial trainset already covers it.
        self._prev_front: set[int] = set(skip_candidate_idxs or frozenset({0}))
        self._expanded_idxs: set[int] = set(self._prev_front)
        self._pending_idxs: set[int] = set()
        self.expansions: list[dict[str, Any]] = []

    def on_pareto_front_updated(self, event: dict[str, Any]) -> None:
        new_front = set(event["new_front"])
        added = new_front - self._prev_front
        self._prev_front = new_front
        self._pending_idxs.update(
            idx for idx in added if idx not in self._expanded_idxs
        )

    def on_iteration_start(self, event: dict[str, Any]) -> None:
        if not self._pending_idxs:
            return
        state = event["state"]
        loader = event["trainset_loader"]
        if not hasattr(loader, "add_items"):
            return

        pending = sorted(self._pending_idxs)
        self._pending_idxs.clear()
        new_examples: list[EvalExample] = []

        for idx in pending:
            if idx in self._expanded_idxs:
                continue
            try:
                candidate = state.program_candidates[idx]
            except Exception:  # noqa: BLE001
                continue
            prompt = (
                candidate.get(COMPONENT_SYSTEM_PROMPT)
                if isinstance(candidate, dict)
                else None
            )
            if not prompt or not str(prompt).strip():
                continue
            prompt = str(prompt)
            score = 0.0
            with contextlib.suppress(Exception):
                score = float(state.program_full_scores_val_set[idx])

            if not self.archive.contains_prompt(prompt):
                self.archive.add(
                    prompt,
                    score=score,
                    source="pareto_front",
                    meta={"candidate_idx": idx, "iteration": event.get("iteration")},
                )

            batch = self._examples_for_elite(prompt)
            new_examples.extend(batch)
            self._expanded_idxs.add(idx)
            record = {
                "iteration": event.get("iteration"),
                "candidate_idx": idx,
                "score": score,
                "seeds": [
                    {"seed": e.seed, "opponent_mode": e.opponent_mode} for e in batch
                ],
            }
            self.expansions.append(record)
            self._log(record)

        if new_examples:
            loader.add_items(new_examples)

    def _examples_for_elite(self, elite_prompt: str) -> list[EvalExample]:
        out: list[EvalExample] = []
        for _ in range(self.elite_seeds_per_prompt):
            out.append(
                EvalExample(
                    seed=self.next_seed,
                    field=self.field,
                    opponent_mode="elite",
                    fixed_opponent_prompt=elite_prompt,
                )
            )
            self.next_seed += 1
        for _ in range(self.mixed_seeds_per_prompt):
            out.append(
                EvalExample(
                    seed=self.next_seed,
                    field=self.field,
                    opponent_mode="mixed",
                )
            )
            self.next_seed += 1
        for _ in range(self.holdout_seeds_per_prompt):
            out.append(
                EvalExample(
                    seed=self.next_seed,
                    field=self.field,
                    opponent_mode="self_holdout",
                )
            )
            self.next_seed += 1
        return out

    def _log(self, record: dict[str, Any]) -> None:
        if self.log_path is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
