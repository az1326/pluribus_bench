"""Opponent prompt sampling for GEPA fields."""

from __future__ import annotations

import random
from pathlib import Path

from pluribus_gepa.archive import PromptArchive
from pluribus_gepa.config import GepaConfig


def baseline_prompt_text(config: GepaConfig) -> str:
    return Path(config.seed_prompt_path).read_text(encoding="utf-8")


def holdout_prompt_text(config: GepaConfig) -> str:
    return Path(config.holdout_template).read_text(encoding="utf-8")


def sample_mixed_opponents(
    archive: PromptArchive,
    *,
    config: GepaConfig,
    current_prompt: str,
    seed: int,
    n: int = 19,
) -> list[str]:
    """
    Sample ``n`` opponent prompts uniformly from:
    baseline template, all archived elites so far, and the candidate under eval.
    """
    rng = random.Random(seed)
    pool = [baseline_prompt_text(config), current_prompt, *archive.prompts()]
    # Dedupe while keeping order so thin archives still have diversity of sources.
    seen: set[str] = set()
    unique: list[str] = []
    for text in pool:
        if text not in seen:
            seen.add(text)
            unique.append(text)
    if not unique:
        unique = [current_prompt]
    return [rng.choice(unique) for _ in range(n)]
