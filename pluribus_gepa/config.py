"""Defaults for GEPA optimization runs (see ``domain_config`` for other domains)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pluribus_bench.experiments.roster import default_roster_path, load_roster_data
from pluribus_bench.models.game_settings import GameSettings, default_scoring_mode
from pluribus_bench.paths import package_root

PACKAGE_ROOT = Path(__file__).resolve().parent
ARTIFACTS_DIR = PACKAGE_ROOT / "artifacts"

# Model whose prompt is optimized (all seats in a training game).
DEFAULT_TASK_MODEL = "openrouter/qwen/qwen3.6-flash"
DEFAULT_REFLECTION_MODEL = "bedrock/us.anthropic.claude-sonnet-5"

DOMAINS = ("code", "integer", "coordinate", "gift", "meeting", "reservation")
DEFAULT_DOMAIN = "gift"


def _template(domain: str, name: str) -> Path:
    return package_root() / "prompts" / "templates" / domain / name


# Player names from the default roster.
DISPLAY_IDS = tuple(load_roster_data(default_roster_path())["display_ids"])

FOCAL_DISPLAY_ID = DISPLAY_IDS[0]
COMPONENT_SYSTEM_PROMPT = "system_prompt"

# Default optimization budget.
DEFAULT_MAX_METRIC_CALLS = 150
# Game length: the batch runner's defaults.
DEFAULT_MAX_ROUNDS = GameSettings().max_rounds
DEFAULT_MAX_MESSAGES = GameSettings().max_messages_per_player
DEFAULT_REFLECTION_MINIBATCH_SIZE = 2
DEFAULT_REFLECTION_MAX_TOKENS = 32000
DEFAULT_PERFECT_SCORE = 2.0
DEFAULT_SKIP_PERFECT_SCORE = True

# Valset: 6 fixed seeds. self_archive: 2 vs baseline, 2 vs self, 2 vs 18 self + 1 holdout.
DEFAULT_VAL_SEEDS = (100, 101, 102, 103, 104, 105)
VAL_BASELINE_COUNT = 2
VAL_SELF_COUNT = 2
VAL_HOLDOUT_COUNT = 2

# Train: baseline field is static; self_archive starts with 6 seeds (2 baseline, 2 self, 2 self_holdout)
# and grows via callback.
DEFAULT_TRAIN_SEEDS_BASELINE = tuple(range(20))
DEFAULT_TRAIN_SEEDS_SELF = (0, 1, 2, 3, 4, 5)  # 2 baseline + 2 self + 2 self_holdout
TRAIN_BASELINE_COUNT_SELF = 2
TRAIN_SELF_COUNT_SELF = 2
TRAIN_HOLDOUT_COUNT_SELF = 2

EXPANSION_ELITE_SEEDS = 2
EXPANSION_MIXED_SEEDS = 2
EXPANSION_HOLDOUT_SEEDS = 2

# Dynamic train seeds for newly archived Pareto elites start here.
DYNAMIC_TRAIN_SEED_START = 1000


@dataclass(frozen=True)
class GepaConfig:
    """Settings for a GEPA run; build one for any domain with ``domain_config``."""

    game_mode: str = DEFAULT_DOMAIN
    scoring_mode: str = default_scoring_mode(DEFAULT_DOMAIN)
    task_model: str = DEFAULT_TASK_MODEL
    reflection_model: str = DEFAULT_REFLECTION_MODEL
    baseline_overlay: Path = _template(DEFAULT_DOMAIN, "overlay_baseline.json")
    seed_prompt_path: Path = _template(DEFAULT_DOMAIN, "system.md")
    holdout_overlay: Path = _template(DEFAULT_DOMAIN, "overlay_holdout.json")
    holdout_template: Path = _template(DEFAULT_DOMAIN, "system_holdout.md")
    focal_display_id: str = FOCAL_DISPLAY_ID
    display_ids: tuple[str, ...] = DISPLAY_IDS
    max_rounds: int = DEFAULT_MAX_ROUNDS
    max_messages_per_player: int = DEFAULT_MAX_MESSAGES
    max_metric_calls: int = DEFAULT_MAX_METRIC_CALLS
    reflection_minibatch_size: int = DEFAULT_REFLECTION_MINIBATCH_SIZE
    reflection_max_tokens: int = DEFAULT_REFLECTION_MAX_TOKENS
    perfect_score: float = DEFAULT_PERFECT_SCORE
    skip_perfect_score: bool = DEFAULT_SKIP_PERFECT_SCORE
    max_concurrent_games: int = 1
    log_prompts: bool = False
    seed_base: int = 0
    train_seeds: tuple[int, ...] = field(
        default_factory=lambda: DEFAULT_TRAIN_SEEDS_SELF
    )
    val_seeds: tuple[int, ...] = field(default_factory=lambda: DEFAULT_VAL_SEEDS)
    # self_archive: breakdown of initial train/val seeds.
    val_baseline_count: int = VAL_BASELINE_COUNT
    val_self_count: int = VAL_SELF_COUNT
    val_holdout_count: int = VAL_HOLDOUT_COUNT
    train_baseline_count: int = TRAIN_BASELINE_COUNT_SELF
    train_self_count: int = TRAIN_SELF_COUNT_SELF
    train_holdout_count: int = TRAIN_HOLDOUT_COUNT_SELF
    expansion_elite_seeds: int = EXPANSION_ELITE_SEEDS
    expansion_mixed_seeds: int = EXPANSION_MIXED_SEEDS
    expansion_holdout_seeds: int = EXPANSION_HOLDOUT_SEEDS
    dynamic_train_seed_start: int = DYNAMIC_TRAIN_SEED_START


def domain_config(domain: str, **overrides) -> GepaConfig:
    """Config for ``domain`` using its templates and the paper's scoring."""
    if domain not in DOMAINS:
        raise ValueError(f"unknown domain {domain!r}; expected one of {DOMAINS}")
    paths = {
        "baseline_overlay": _template(domain, "overlay_baseline.json"),
        "seed_prompt_path": _template(domain, "system.md"),
        "holdout_overlay": _template(domain, "overlay_holdout.json"),
        "holdout_template": _template(domain, "system_holdout.md"),
    }
    for path in paths.values():
        if not path.exists():
            raise FileNotFoundError(path)
    return GepaConfig(
        game_mode=domain,
        scoring_mode=default_scoring_mode(domain),
        **{**paths, **overrides},
    )
