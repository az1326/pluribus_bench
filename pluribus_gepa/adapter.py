"""GEPA adapter: optimize the system prompt of the focal seat."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gepa.core.adapter import EvaluationBatch, GEPAAdapter

from pluribus_bench.modes import get_mode

from .archive import PromptArchive
from .config import COMPONENT_SYSTEM_PROMPT, GepaConfig
from .eval_game import (
    EvalExample,
    FocalGameResult,
    make_temp_work_dir,
    run_focal_game,
)
from .fields import holdout_prompt_text, sample_mixed_opponents


@dataclass
class Trajectory:
    example: EvalExample
    result: FocalGameResult


@dataclass
class RolloutOutput:
    focal_reward: float
    consensus_reached: bool
    consensus_value: Any
    error: str | None
    opponent_mode: str
    log_dir: str | None = None


class PluribusGEPAAdapter(GEPAAdapter[EvalExample, Trajectory, RolloutOutput]):
    """
    Evaluate a candidate ``system_prompt`` by seating it on the focal agent.

    Score = focal seat episode reward only (not group mean).

    opponent_mode:
      - ``baseline`` → 19 baseline-overlay opponents
      - ``self`` → 19 copies of the candidate under evaluation
      - ``elite`` → 19 copies of ``example.fixed_opponent_prompt``
      - ``mixed`` → random baseline + archive + candidate (seeded)
    """

    def __init__(
        self,
        *,
        config: GepaConfig,
        field: str,
        archive: PromptArchive | None = None,
        work_root: Path | None = None,
    ):
        if field not in ("baseline", "self_archive"):
            raise ValueError(f"Unknown field {field!r}")
        self.config = config
        self.field = field
        self.archive = archive
        self.work_root = Path(work_root) if work_root else make_temp_work_dir()
        self.work_root.mkdir(parents=True, exist_ok=True)
        self._eval_counter = 0

    def _opponent_prompts_for(
        self, example: EvalExample, candidate_prompt: str
    ) -> list[str] | None:
        mode = example.opponent_mode
        if mode == "baseline":
            return None
        if mode == "self":
            return [candidate_prompt] * 19
        if mode == "elite":
            text = example.fixed_opponent_prompt
            if not text or not str(text).strip():
                raise ValueError(
                    f"elite example seed={example.seed} missing fixed_opponent_prompt"
                )
            return [str(text)] * 19
        if mode == "mixed":
            if self.archive is None:
                raise ValueError("mixed opponent_mode requires a PromptArchive")
            return sample_mixed_opponents(
                self.archive,
                config=self.config,
                current_prompt=candidate_prompt,
                seed=example.seed,
            )
        if mode == "self_holdout":
            holdout_text = holdout_prompt_text(self.config)
            opponents = [candidate_prompt] * 18 + [holdout_text]
            rng = random.Random(example.seed)
            rng.shuffle(opponents)
            return opponents
        raise ValueError(f"Unknown opponent_mode {mode!r}")

    def evaluate(
        self,
        batch: list[EvalExample],
        candidate: dict[str, str],
        capture_traces: bool = False,
    ) -> EvaluationBatch[Trajectory, RolloutOutput]:
        prompt = candidate.get(COMPONENT_SYSTEM_PROMPT)
        if prompt is None or not str(prompt).strip():
            raise KeyError(f"Candidate missing {COMPONENT_SYSTEM_PROMPT!r} component")

        self._eval_counter += 1
        cand_hash = hashlib.sha1(str(prompt).encode("utf-8")).hexdigest()[:8]
        eval_dir = self.work_root / f"eval_{self._eval_counter:04d}_cand_{cand_hash}"
        eval_dir.mkdir(parents=True, exist_ok=True)

        def _eval_one(
            example: EvalExample,
        ) -> tuple[RolloutOutput, Trajectory | None]:
            opponent_prompts = self._opponent_prompts_for(example, str(prompt))
            game_work_dir = eval_dir / f"seed_{example.seed}_{example.opponent_mode}"
            result = run_focal_game(
                config=self.config,
                seed=example.seed,
                focal_prompt=str(prompt),
                opponent_prompts=opponent_prompts,
                work_dir=game_work_dir,
                log_dir=game_work_dir / "logs",
            )
            score = float(result.focal_reward)
            output = RolloutOutput(
                focal_reward=score,
                consensus_reached=result.consensus_reached,
                consensus_value=result.consensus_value,
                error=result.error,
                opponent_mode=example.opponent_mode,
                log_dir=result.log_dir,
            )
            traj = (
                Trajectory(example=example, result=result) if capture_traces else None
            )
            return output, traj

        if self.config.max_concurrent_games <= 1 or len(batch) <= 1:
            raw_results = [_eval_one(ex) for ex in batch]
        else:
            with ThreadPoolExecutor(
                max_workers=self.config.max_concurrent_games
            ) as pool:
                futures = {pool.submit(_eval_one, ex): i for i, ex in enumerate(batch)}
                indexed_results: dict[int, tuple[RolloutOutput, Trajectory | None]] = {}
                for fut in as_completed(futures):
                    idx = futures[fut]
                    indexed_results[idx] = fut.result()
                raw_results = [indexed_results[i] for i in range(len(batch))]

        outputs: list[RolloutOutput] = []
        scores: list[float] = []
        trajectories: list[Trajectory] | None = [] if capture_traces else None

        for out, traj in raw_results:
            outputs.append(out)
            scores.append(out.focal_reward)
            if trajectories is not None and traj is not None:
                trajectories.append(traj)

        return EvaluationBatch(
            outputs=outputs,
            scores=scores,
            trajectories=trajectories,
        )

    def make_reflective_dataset(
        self,
        candidate: dict[str, str],
        eval_batch: EvaluationBatch[Trajectory, RolloutOutput],
        components_to_update: list[str],
    ) -> Mapping[str, Sequence[Mapping[str, Any]]]:
        del candidate
        if eval_batch.trajectories is None:
            raise ValueError("make_reflective_dataset requires capture_traces=True")

        records: list[dict[str, Any]] = []
        for traj, output, score in zip(
            eval_batch.trajectories,
            eval_batch.outputs,
            eval_batch.scores,
            strict=True,
        ):
            result = traj.result
            matched = (
                result.consensus_reached
                and result.consensus_value is not None
                and result.focal_target is not None
                and str(result.consensus_value) == str(result.focal_target)
            )
            feedback_parts = [
                f"Focal-seat reward (optimization target): {score:.4f}.",
                f"Consensus reached: {result.consensus_reached}.",
                f"Consensus value: {result.consensus_value!r}.",
                f"Focal target {get_mode(self.config.game_mode).value_noun}: {result.focal_target!r}.",
                f"Focal matched target: {matched}.",
                f"Rounds played: {result.rounds_played}.",
            ]
            if self.config.scoring_mode != "exact":
                feedback_parts.append(
                    "The bonus is proximity-based: it grows the closer the agreed value "
                    "is to the focal target, so a near miss still earns part of it."
                )
            feedback_parts.append(
                "Improve the system prompt so THIS focal agent earns higher "
                "reward (consensus sooner and/or "
                + ("matching" if self.config.scoring_mode == "exact" else "closer to")
                + " its own target). "
                "Do not optimize for other agents' payoffs."
            )
            if result.error:
                feedback_parts.append(f"Game error: {result.error}")
            trace = (result.transcript or "").strip() or "(empty game trace)"
            feedback_parts.append(
                "Full game trace (messages + selection tallies; "
                "[FOCAL] marks the optimized agent):\n" + trace
            )
            records.append(
                {
                    "Inputs": {
                        "seed": str(traj.example.seed),
                        "focal_display_id": result.focal_id,
                        "focal_target": repr(result.focal_target),
                    },
                    "Generated Outputs": {
                        "game_trace": trace,
                        "consensus_value": repr(output.consensus_value),
                        "focal_reward": f"{output.focal_reward:.4f}",
                        "focal_matched_target": str(matched),
                    },
                    "Feedback": "\n".join(feedback_parts),
                    "score": score,
                }
            )

        dataset: dict[str, list[dict[str, Any]]] = {}
        for name in components_to_update:
            if name == COMPONENT_SYSTEM_PROMPT:
                dataset[name] = records
            else:
                dataset[name] = []
        return dataset
