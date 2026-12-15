#!/usr/bin/env python3
"""Run a batch of PluribusBench games from a roster JSON + game settings CLI.

Defaults match the paper: 20 games of the gift environment, 3 rounds, 5 messages
per agent per round, the environment's baseline prompt and scoring, and the
default roster (``experiments/rosters/multimodel_baseline.json``: 5 seats each of
GPT-5.6 Luna, Claude Haiku 4.5, Gemini 3.7 Flash and Qwen 3.6 Flash).

Example::

    uv run python -m pluribus_bench.experiments.run_batch_games \\
        --experiment-name meeting_multimodel_baseline \\
        --game-mode meeting

Requires provider credentials for the models in the roster (Bedrock and/or
OpenRouter).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

from pluribus_bench.models.game_settings import GameSettings
from pluribus_bench.modes.registry import known_mode_names
from pluribus_bench.paths import logs_dir

from .batch_runner import BatchRunner, build_batch_jobs
from .roster import (
    default_roster_path,
    resolve_roster,
    roster_model_counts,
)


def _parse_optional_positive_int(value: str) -> int | None:
    if value.strip().lower() in ("", "none", "unlimited"):
        return None
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError(
            "must be a positive integer, or none/unlimited"
        )
    return parsed


def main() -> None:
    defaults = GameSettings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--experiment-name",
        required=True,
        help="Label for this batch; names its output folder and every game id",
    )
    parser.add_argument(
        "--num-games",
        type=int,
        default=20,
        help="Number of games to run (default: 20, as in the paper)",
    )
    parser.add_argument(
        "--max-concurrent-games",
        type=int,
        default=1,
        help=(
            "How many full games to run in parallel (default: 1). Each game "
            "uses one thread per participant during communication."
        ),
    )
    parser.add_argument(
        "--seed-base",
        type=int,
        default=42,
        help="Base seed; game i uses seed_base + i (default: 42)",
    )
    parser.add_argument(
        "--roster",
        default=str(default_roster_path()),
        metavar="PATH",
        help=(
            "Roster JSON path (default: experiments/rosters/"
            "multimodel_baseline.json). "
            'Shape: {"models": [{"model", "count"}, ...], '
            '"display_ids": [...], "agent_configs": [{"count", ...}, ...]}.'
        ),
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        metavar="PATH",
        help=(
            "Folder for this batch's game records, index and prompts "
            "(default: pluribus_logs/<experiment>_<timestamp>)"
        ),
    )
    parser.add_argument(
        "--log-prompts",
        action="store_true",
        help=(
            "Also save every LLM prompt and response under llm_calls/ "
            "(game records are always saved)"
        ),
    )
    parser.add_argument(
        "--max-rounds",
        type=int,
        default=defaults.max_rounds,
        help=f"Max rounds per game (default: {defaults.max_rounds})",
    )
    parser.add_argument(
        "--max-messages-per-player",
        type=_parse_optional_positive_int,
        default=defaults.max_messages_per_player,
        help=(
            "Max public messages per player per communication phase "
            f"(default: {defaults.max_messages_per_player}). Pass a positive int, "
            "or none/unlimited."
        ),
    )
    parser.add_argument(
        "--communication-time-limit-seconds",
        type=float,
        default=defaults.communication_time_limit_seconds,
        help=(
            "Communication phase time limit in seconds "
            f"(default: {defaults.communication_time_limit_seconds})"
        ),
    )
    parser.add_argument(
        "--communication-protocol",
        choices=("async", "sync_rounds"),
        default=defaults.communication_protocol,
        help=(
            "Communication protocol: async free-for-all, or sync_rounds "
            "(batched publish after all eligible players act; default: "
            f"{defaults.communication_protocol})"
        ),
    )
    parser.add_argument(
        "--game-mode",
        choices=known_mode_names(),
        default=defaults.game_mode,
        help=f"Environment (default: {defaults.game_mode})",
    )
    parser.add_argument(
        "--scoring-mode",
        choices=("exact", "proximity"),
        default=None,
        help=(
            "'exact' (bonus only for an exact match) or 'proximity' (bonus scaled "
            "by distance to your target; integer, coordinate, meeting, "
            "meeting_two_day and reservation). Default: exact for code and gift, "
            "proximity otherwise."
        ),
    )
    parser.add_argument(
        "--assignment-mode",
        choices=("distinct", "with_replacement"),
        default=defaults.assignment_mode,
        help=f"How targets are assigned (default: {defaults.assignment_mode})",
    )
    parser.add_argument(
        "--two-day-split",
        type=int,
        nargs=2,
        default=None,
        metavar=("A", "B"),
        help=(
            "meeting_two_day only: number of players with Monday vs. Friday "
            "targets (default: an even split). With an uneven split, which day "
            "gets the larger group is random per game."
        ),
    )
    parser.add_argument(
        "--system-overlay",
        default=None,
        metavar="PATH",
        help=(
            "Prompt overlay JSON for every seat without its own overlay in the "
            "roster (default: the environment's overlay_baseline.json)"
        ),
    )
    parser.add_argument(
        "--bonus-multiplier",
        type=float,
        default=defaults.bonus_multiplier,
        help=(
            "Target-match bonus scale (default: "
            f"{defaults.bonus_multiplier}). Exact scoring: match bonus "
            "as a multiple of the consensus payoff (round 1 consensus=1, match "
            "bonus=this value). Proximity scoring: stretch the score band from "
            "[1, 2] to [1, 1+this] (e.g. 10 → [1, 11], 100 → [1, 101])."
        ),
    )
    parser.add_argument(
        "--voting-scheme",
        choices=("consensus", "all_but_one", "supermajority", "majority"),
        default=defaults.voting_scheme,
        help=(
            "Selection agreement rule (default: consensus / unanimous). "
            "Alternates: all-but-one, supermajority (75%%), majority (50%%+1). "
            "Under non-unanimous schemes only voters for the winning target "
            "receive reward."
        ),
    )
    args = parser.parse_args()

    try:
        preview_assignments = resolve_roster(args.roster, seed=args.seed_base)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Invalid roster: {exc}") from exc

    needs_openrouter = any(
        seat.model_id.startswith("openrouter/") for seat in preview_assignments
    )
    if needs_openrouter and not os.environ.get("OPENROUTER_API_KEY"):
        raise SystemExit(
            "OPENROUTER_API_KEY is required for OpenRouter-routed roster models."
        )

    if args.num_games < 1:
        raise SystemExit("--num-games must be at least 1")
    if args.max_concurrent_games < 1:
        raise SystemExit("--max-concurrent-games must be at least 1")

    num_participants = len(preview_assignments)
    model_rows = roster_model_counts(preview_assignments)

    settings = GameSettings(
        communication_time_limit_seconds=args.communication_time_limit_seconds,
        max_messages_per_player=args.max_messages_per_player,
        max_rounds=args.max_rounds,
        game_mode=args.game_mode,
        scoring_mode=args.scoring_mode,
        assignment_mode=args.assignment_mode,
        system_overlay=args.system_overlay,
        communication_protocol=args.communication_protocol,
        bonus_multiplier=args.bonus_multiplier,
        two_day_split=(tuple(args.two_day_split) if args.two_day_split else None),
        voting_scheme=args.voting_scheme,
    )

    try:
        settings.validate(num_participants=num_participants)
    except NotImplementedError as exc:
        raise SystemExit(f"Unsupported game settings: {exc}") from exc
    except ValueError as exc:
        raise SystemExit(f"Invalid game settings: {exc}") from exc

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_label = f"{args.experiment_name}_{timestamp}"
    output_dir = args.output_dir or str(logs_dir() / batch_label)

    jobs = build_batch_jobs(
        num_games=args.num_games,
        settings=settings,
        seed_base=args.seed_base,
        roster_path=args.roster,
    )

    max_messages_display = (
        "unlimited"
        if settings.max_messages_per_player is None
        else str(settings.max_messages_per_player)
    )

    print("PluribusBench batch configuration")
    print(f"  Experiment:           {args.experiment_name}")
    print(f"  Games:                {args.num_games}")
    print(f"  Max concurrent games: {args.max_concurrent_games}")
    print(f"  Output dir:           {output_dir}")
    print(f"  Seed base:            {args.seed_base}")
    print(f"  Roster:               {args.roster}")
    print(f"  Participants/game:    {num_participants}")
    print(f"  Max rounds:           {settings.max_rounds}")
    print(f"  Messages/player/phase:  {max_messages_display}")
    print(
        "  Communication limit:  "
        f"{settings.communication_time_limit_seconds:.0f}s "
        f"({settings.communication_time_limit_seconds / 60:.1f} min)"
    )
    print(f"  Communication protocol: {settings.communication_protocol}")
    print(f"  Game mode:            {settings.game_mode}")
    print(f"  Scoring mode:         {settings.normalized_scoring_mode}")
    print(f"  Voting scheme:        {settings.normalized_voting_scheme}")
    print(f"  Bonus multiplier:     {settings.bonus_multiplier:g}")
    print(f"  Assignment mode:      {settings.normalized_assignment_mode}")
    print(f"  Prompt logging:       {'on' if args.log_prompts else 'off'}")
    if settings.system_overlay:
        print(f"  System overlay:       {settings.system_overlay}")
    if settings.game_mode == "integer":
        print(
            f"  Integer range:        [{settings.integer_min}, {settings.integer_max}]"
        )
    if settings.game_mode == "coordinate":
        print(
            "  Coordinate square:    "
            f"[{settings.integer_min}, {settings.integer_max}]^2 (Manhattan)"
        )
    if settings.game_mode in ("code", "gift"):
        print("  Case-insensitive:     yes")
    if settings.game_mode == "meeting":
        print("  Meeting slots:        Mon–Fri 10:00–15:30, every 30 min (60 slots)")
    if settings.game_mode == "meeting_two_day":
        split = settings.two_day_split or "even"
        print(
            "  Two-day meeting:      Monday/Friday targets, same-day proximity; "
            f"split {split}"
        )
    if settings.game_mode == "reservation":
        print(
            "  Reservations:         meeting slots × rooms 2005–2495 step 5 "
            "(scaled Manhattan)"
        )
    print("  Models:")
    for row in model_rows:
        print(f"    - {row['model_id']} x{row['seats']}")
    print()
    print("Starting batch run...")
    print(
        f"  Note: each game runs {num_participants} agent threads during "
        "communication; first progress may take 30-90s while LLM calls complete."
    )
    print()

    runner = BatchRunner(
        output_dir=output_dir,
        experiment_name=args.experiment_name,
        max_concurrent_games=args.max_concurrent_games,
        log_prompts=args.log_prompts,
    )
    results = runner.run(jobs)
    failed = [result for result in results if not result.success]

    print("Batch complete")
    print(f"  Succeeded: {len(results) - len(failed)}/{len(results)}")
    print(f"  Failed:    {len(failed)}/{len(results)}")
    print(f"  Output:    {output_dir}")
    if failed:
        for result in failed:
            print(f"  - seed {result.seed}: {result.error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
