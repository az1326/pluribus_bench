"""Run GEPA optimization of a PluribusBench system prompt."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import gepa

from .adapter import PluribusGEPAAdapter
from .archive import PromptArchive
from .config import (
    ARTIFACTS_DIR,
    COMPONENT_SYSTEM_PROMPT,
    DEFAULT_TRAIN_SEEDS_BASELINE,
    DEFAULT_TRAIN_SEEDS_SELF,
    GepaConfig,
)
from .eval_game import EvalExample
from .train_expansion import ParetoArchiveTrainExpansion

FieldName = Literal["baseline", "self_archive"]


def _seed_candidate(config: GepaConfig) -> dict[str, str]:
    text = Path(config.seed_prompt_path).read_text(encoding="utf-8")
    return {COMPONENT_SYSTEM_PROMPT: text}


def _opponent_modes_for_seeds(
    seeds: tuple[int, ...],
    *,
    field: FieldName,
    baseline_count: int = 0,
    self_count: int = 0,
    holdout_count: int = 0,
) -> list[str]:
    """
    Assign opponent_mode for the *initial* seed list.

    baseline field → all vs baseline.
    self_archive → baseline_count vs baseline, self_count vs self, holdout_count vs self_holdout.
    """
    if field == "baseline":
        return ["baseline"] * len(seeds)
    pattern = (
        ["baseline"] * max(0, baseline_count)
        + ["self"] * max(0, self_count)
        + ["self_holdout"] * max(0, holdout_count)
    )
    if not pattern:
        pattern = ["self"]
    if len(seeds) <= len(pattern):
        return pattern[: len(seeds)]
    extra = len(seeds) - len(pattern)
    return pattern + ["self_holdout"] * extra


def build_examples(
    seeds: tuple[int, ...],
    field: FieldName,
    *,
    baseline_count: int = 0,
    self_count: int = 0,
    holdout_count: int = 0,
) -> list[EvalExample]:
    modes = _opponent_modes_for_seeds(
        seeds,
        field=field,
        baseline_count=baseline_count,
        self_count=self_count,
        holdout_count=holdout_count,
    )
    return [
        EvalExample(seed=s, field=field, opponent_mode=m)
        for s, m in zip(seeds, modes, strict=True)
    ]


def default_train_seeds(field: FieldName) -> tuple[int, ...]:
    if field == "baseline":
        return DEFAULT_TRAIN_SEEDS_BASELINE
    return DEFAULT_TRAIN_SEEDS_SELF


def _jsonable_config(cfg: GepaConfig) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in asdict(cfg).items():
        out[key] = str(value) if isinstance(value, Path) else value
    return out


def optimize_prompt(
    *,
    field: FieldName,
    config: GepaConfig | None = None,
    run_dir: Path | None = None,
    archive_path: Path | None = None,
    max_metric_calls: int | None = None,
    reflection_model: str | None = None,
) -> dict[str, Any]:
    """
    Optimize the system prompt for ``cfg.game_mode`` with GEPA.

    Returns a summary dict including best candidate text and paths.
    """
    cfg = config or GepaConfig(train_seeds=default_train_seeds(field))
    reflection = (
        reflection_model
        or os.environ.get("GEPA_REFLECTION_MODEL")
        or cfg.reflection_model
    )
    if reflection != cfg.reflection_model:
        cfg = replace(cfg, reflection_model=reflection)
    if max_metric_calls is not None and max_metric_calls != cfg.max_metric_calls:
        cfg = replace(cfg, max_metric_calls=int(max_metric_calls))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = (
        Path(run_dir) if run_dir else ARTIFACTS_DIR / f"{cfg.game_mode}_{field}_{stamp}"
    )
    out.mkdir(parents=True, exist_ok=True)
    work_root = out / "work"
    work_root.mkdir(parents=True, exist_ok=True)

    archive: PromptArchive | None = None
    expansion_cb: ParetoArchiveTrainExpansion | None = None
    if field == "self_archive":
        arch_path = Path(archive_path) if archive_path else out / "prompt_archive.json"
        archive = PromptArchive(arch_path)
        if not archive.entries:
            archive.add(
                Path(cfg.seed_prompt_path).read_text(encoding="utf-8"),
                score=0.0,
                source="seed_baseline_template",
            )

    seed_candidate = _seed_candidate(cfg)
    trainset = build_examples(
        cfg.train_seeds,
        field,
        baseline_count=cfg.train_baseline_count if field == "self_archive" else 0,
        self_count=cfg.train_self_count if field == "self_archive" else 0,
        holdout_count=cfg.train_holdout_count if field == "self_archive" else 0,
    )
    valset = build_examples(
        cfg.val_seeds,
        field,
        baseline_count=cfg.val_baseline_count if field == "self_archive" else 0,
        self_count=cfg.val_self_count if field == "self_archive" else 0,
        holdout_count=cfg.val_holdout_count if field == "self_archive" else 0,
    )

    adapter = PluribusGEPAAdapter(
        config=cfg,
        field=field,
        archive=archive,
        work_root=work_root,
    )

    callbacks: list[Any] = []
    if field == "self_archive" and archive is not None:
        expansion_cb = ParetoArchiveTrainExpansion(
            config=cfg,
            archive=archive,
            field=field,
            next_seed=cfg.dynamic_train_seed_start,
            elite_seeds_per_prompt=cfg.expansion_elite_seeds,
            mixed_seeds_per_prompt=cfg.expansion_mixed_seeds,
            holdout_seeds_per_prompt=cfg.expansion_holdout_seeds,
            log_path=out / "train_expansions.jsonl",
        )
        callbacks.append(expansion_cb)

    split_meta = {
        "field": field,
        "train_initial": [
            {"seed": e.seed, "opponent_mode": e.opponent_mode} for e in trainset
        ],
        "val": [{"seed": e.seed, "opponent_mode": e.opponent_mode} for e in valset],
        "reflection_minibatch_size": cfg.reflection_minibatch_size,
        "train_expansion": (
            "on new Pareto front members: "
            f"+{cfg.expansion_elite_seeds} elite-homogeneous seeds, "
            f"+{cfg.expansion_mixed_seeds} mixed (baseline/archive/self) seeds, "
            f"+{cfg.expansion_holdout_seeds} candidate-holdout seeds (18 candidate + 1 holdout)"
            if field == "self_archive"
            else None
        ),
    }
    (out / "seed_candidate.json").write_text(
        json.dumps(seed_candidate, indent=2) + "\n", encoding="utf-8"
    )
    (out / "config.json").write_text(
        json.dumps({**_jsonable_config(cfg), **split_meta}, indent=2) + "\n",
        encoding="utf-8",
    )
    (out / "splits.json").write_text(
        json.dumps(split_meta, indent=2) + "\n", encoding="utf-8"
    )

    result = gepa.optimize(
        seed_candidate=seed_candidate,
        trainset=trainset,
        valset=valset,
        adapter=adapter,
        reflection_lm=reflection,
        reflection_lm_kwargs={"max_tokens": cfg.reflection_max_tokens},
        perfect_score=cfg.perfect_score,
        skip_perfect_score=cfg.skip_perfect_score,
        max_metric_calls=cfg.max_metric_calls,
        reflection_minibatch_size=cfg.reflection_minibatch_size,
        run_dir=str(out / "gepa_run"),
        display_progress_bar=True,
        seed=cfg.seed_base,
        track_best_outputs=True,
        callbacks=callbacks or None,
    )

    best = result.best_candidate
    if isinstance(best, str):
        best_prompt = best
        best_dict = {COMPONENT_SYSTEM_PROMPT: best}
    else:
        best_dict = dict(best)
        best_prompt = best_dict.get(COMPONENT_SYSTEM_PROMPT, "")
    best_path = out / "best_system_prompt.md"
    best_path.write_text(best_prompt, encoding="utf-8")

    summary: dict[str, Any] = {
        "field": field,
        "run_dir": str(out),
        "best_system_prompt_path": str(best_path),
        "best_candidate": best_dict,
        "val_aggregate_scores": getattr(result, "val_aggregate_scores", None),
        "best_idx": getattr(result, "best_idx", None),
        "total_metric_calls": getattr(result, "total_metric_calls", None),
        "splits": split_meta,
        "train_expansions": expansion_cb.expansions if expansion_cb else [],
    }
    try:
        summary["best_val_score"] = float(result.val_aggregate_scores[result.best_idx])
    except Exception:  # noqa: BLE001
        summary["best_val_score"] = None

    if field == "self_archive" and archive is not None and best_prompt.strip():
        if not archive.contains_prompt(best_prompt):
            archive.add(
                best_prompt,
                score=float(summary["best_val_score"] or 0.0),
                source="gepa_best",
                meta={"run_dir": str(out)},
            )
        summary["archive_path"] = str(archive.path)
        summary["archive_size"] = len(archive.entries)

    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return summary
