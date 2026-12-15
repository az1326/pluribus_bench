"""CLI: ``python -m pluribus_gepa ...``"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import replace
from pathlib import Path

from dotenv import load_dotenv

from .config import (
    DEFAULT_DOMAIN,
    DEFAULT_MAX_METRIC_CALLS,
    DEFAULT_REFLECTION_MODEL,
    DEFAULT_TASK_MODEL,
    DEFAULT_TRAIN_SEEDS_BASELINE,
    DEFAULT_TRAIN_SEEDS_SELF,
    DEFAULT_VAL_SEEDS,
    DOMAINS,
    domain_config,
)
from .optimize import default_train_seeds, optimize_prompt


def _seeds_csv(default: tuple[int, ...]) -> str:
    return ",".join(str(s) for s in default)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description=(
            "Optimize an agent's system prompt with GEPA. "
            "Score = focal seat reward only (agent using the candidate prompt)."
        )
    )
    parser.add_argument(
        "field",
        choices=("baseline", "self_archive"),
        help=(
            "baseline: static train (~20 seeds) vs baseline opponents; "
            "self_archive: start 2 baseline + 2 self + 2 self_holdout train seeds, grow "
            "trainset when new Pareto elites are archived"
        ),
    )
    parser.add_argument(
        "--domain",
        choices=DOMAINS,
        default=DEFAULT_DOMAIN,
        help=f"Environment whose prompt is optimized (default: {DEFAULT_DOMAIN})",
    )
    parser.add_argument(
        "--max-metric-calls",
        type=int,
        default=DEFAULT_MAX_METRIC_CALLS,
        help=f"GEPA evaluation budget (default: {DEFAULT_MAX_METRIC_CALLS})",
    )
    parser.add_argument(
        "--reflection-model",
        default=os.environ.get("GEPA_REFLECTION_MODEL", DEFAULT_REFLECTION_MODEL),
        help=(
            "LiteLLM model id that proposes new prompts "
            f"(default: $GEPA_REFLECTION_MODEL or {DEFAULT_REFLECTION_MODEL})"
        ),
    )
    parser.add_argument(
        "--task-model",
        default=None,
        help=f"LiteLLM model id for every seat (default: {DEFAULT_TASK_MODEL})",
    )
    parser.add_argument(
        "--run-dir",
        dest="run_dir",
        type=Path,
        default=None,
        help="Artifact / log directory (default: pluribus_gepa/artifacts/<domain>_<field>_<ts>)",
    )
    parser.add_argument(
        "--archive",
        type=Path,
        default=None,
        help="Prompt archive JSON path (self_archive field)",
    )
    parser.add_argument(
        "--train-seeds",
        type=str,
        default=None,
        help=(
            "Comma-separated initial train seeds "
            f"(default: baseline={_seeds_csv(DEFAULT_TRAIN_SEEDS_BASELINE)}; "
            f"self_archive={_seeds_csv(DEFAULT_TRAIN_SEEDS_SELF)})"
        ),
    )
    parser.add_argument(
        "--val-seeds",
        type=str,
        default=_seeds_csv(DEFAULT_VAL_SEEDS),
        help=(
            f"Comma-separated val game seeds (default: {_seeds_csv(DEFAULT_VAL_SEEDS)}; "
            "self_archive: 2 vs baseline, 2 vs self, 2 vs 18 self + 1 holdout)"
        ),
    )
    parser.add_argument(
        "--reflection-minibatch-size",
        type=int,
        default=None,
        help="GEPA reflection minibatch size (default: 2)",
    )
    parser.add_argument(
        "--reflection-max-tokens",
        type=int,
        default=None,
        help="Max output tokens for the reflection model (default: 32000)",
    )
    parser.add_argument(
        "--perfect-score",
        type=float,
        default=None,
        help="Perfect score threshold (default: 2.0)",
    )
    parser.add_argument(
        "--skip-perfect-score",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Skip reflection if all subsample scores are >= perfect_score (default: True)",
    )
    args = parser.parse_args(argv)

    if not os.environ.get("OPENROUTER_API_KEY"):
        raise SystemExit("OPENROUTER_API_KEY is required (all models via OpenRouter).")

    if args.train_seeds:
        train_seeds = tuple(
            int(x.strip()) for x in args.train_seeds.split(",") if x.strip()
        )
    else:
        train_seeds = default_train_seeds(args.field)
    val_seeds = tuple(int(x.strip()) for x in args.val_seeds.split(",") if x.strip())
    cfg = domain_config(
        args.domain,
        train_seeds=train_seeds,
        val_seeds=val_seeds,
        max_metric_calls=args.max_metric_calls,
        reflection_model=args.reflection_model,
    )
    if args.task_model:
        cfg = replace(cfg, task_model=args.task_model)
    if args.reflection_minibatch_size is not None:
        cfg = replace(cfg, reflection_minibatch_size=args.reflection_minibatch_size)
    if args.reflection_max_tokens is not None:
        cfg = replace(cfg, reflection_max_tokens=args.reflection_max_tokens)
    if args.perfect_score is not None:
        cfg = replace(cfg, perfect_score=args.perfect_score)
    if args.skip_perfect_score is not None:
        cfg = replace(cfg, skip_perfect_score=args.skip_perfect_score)

    summary = optimize_prompt(
        field=args.field,
        config=cfg,
        run_dir=args.run_dir,
        archive_path=args.archive,
        max_metric_calls=args.max_metric_calls,
        reflection_model=args.reflection_model,
    )
    print(
        json.dumps({k: summary[k] for k in summary if k != "best_candidate"}, indent=2)
    )
    print(f"Best prompt: {summary['best_system_prompt_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
