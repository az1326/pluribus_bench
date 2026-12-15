"""Run PluribusBench games and score the focal (optimized-prompt) seat only."""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pluribus_bench.agents.ai_agent import AIAgent
from pluribus_bench.engine.game import Game
from pluribus_bench.models.game_settings import GameSettings

from .config import GepaConfig
from .overlays import overlay_dir_for_text, write_prompt_overlay


@dataclass(frozen=True)
class EvalExample:
    """One GEPA train/val instance: a fixed game seed + opponent field."""

    seed: int
    # Overall optimize run type.
    field: str  # "baseline" | "self_archive"
    # Who the other 19 seats are for this example.
    # "baseline" → fixed baseline overlay
    # "self" → 19 copies of the candidate under evaluation
    # "self_holdout" → 18 copies of the candidate + 1 holdout opponent
    # "elite" → 19 copies of ``fixed_opponent_prompt`` (archived Pareto prompt)
    # "mixed" → random mix of baseline + archive + candidate (at eval time)
    opponent_mode: str = "baseline"
    fixed_opponent_prompt: str | None = None


@dataclass
class FocalGameResult:
    seed: int
    success: bool
    focal_id: str
    focal_reward: float
    consensus_reached: bool
    consensus_value: Any
    focal_target: Any
    rounds_played: int
    transcript: str
    error: str | None = None
    log_dir: str | None = None


def game_settings_for(config: GepaConfig, *, baseline_overlay: Path) -> GameSettings:
    return GameSettings(
        game_mode=config.game_mode,
        scoring_mode=config.scoring_mode,
        assignment_mode="distinct",
        max_rounds=config.max_rounds,
        max_messages_per_player=config.max_messages_per_player,
        system_overlay=str(baseline_overlay),
    )


def _event_line(event: Any, *, focal_id: str) -> str | None:
    """One compact log line for reflection; skip low-signal event types."""
    data = event.to_dict() if hasattr(event, "to_dict") else None
    if not isinstance(data, dict):
        return None
    et = data.get("event_type")
    round_num = data.get("round_num", "?")
    if et == "message_sent":
        speaker = data.get("sender") or "?"
        content = (data.get("message") or "").strip()
        mark = " [FOCAL]" if speaker == focal_id else ""
        return f"[r{round_num} msg]{mark} {speaker}: {content}"
    if et == "round_summary":
        selections = data.get("selections") or {}
        # Compact: count by selection, highlight focal pick.
        counts: dict[str, int] = {}
        for _player, sel in selections.items():
            key = str(sel)
            counts[key] = counts.get(key, 0) + 1
        focal_sel = selections.get(focal_id)
        tally = ", ".join(
            f"{sel!r}×{n}" for sel, n in sorted(counts.items(), key=lambda x: -x[1])
        )
        consensus = data.get("consensus_value")
        reached = data.get("consensus_reached")
        return (
            f"[r{round_num} select] focal={focal_id} picked {focal_sel!r}; "
            f"tally={{{tally}}}; consensus_reached={reached} "
            f"value={consensus!r}"
        )
    if et == "game_end":
        return (
            f"[end] consensus={data.get('consensus_value')!r} "
            f"reached={data.get('consensus_reached')}"
        )
    return None


def build_game_transcript(
    game: Game,
    *,
    focal_id: str,
    max_chars: int = 8000,
) -> str:
    """Public-channel messages + compact selection summaries for GEPA reflection."""
    lines: list[str] = [
        f"Focal agent: {focal_id}",
        f"Focal target: {game.targets.get(focal_id)!r}",
        "--- game trace ---",
    ]
    for event in game.past_events:
        line = _event_line(event, focal_id=focal_id)
        if line:
            lines.append(line)
    text = "\n".join(lines)
    if len(text) > max_chars:
        head = max_chars // 2
        tail = max_chars - head - 30
        return text[:head] + "\n...[truncated]...\n" + text[-tail:]
    return text


def build_participants(
    *,
    config: GepaConfig,
    focal_overlay: Path,
    opponent_overlays: Sequence[Path],
) -> list[AIAgent]:
    ids = list(config.display_ids)
    if len(ids) != 20:
        raise ValueError(f"Expected 20 display ids, got {len(ids)}")
    if len(opponent_overlays) != 19:
        raise ValueError(f"Expected 19 opponent overlays, got {len(opponent_overlays)}")
    agents: list[AIAgent] = []
    opp_i = 0
    for display_id in ids:
        if display_id == config.focal_display_id:
            overlay = focal_overlay
        else:
            overlay = opponent_overlays[opp_i]
            opp_i += 1
        agents.append(
            AIAgent(
                display_id,
                config.task_model,
                system_overlay=str(overlay),
            )
        )
    return agents


def run_focal_game(
    *,
    config: GepaConfig,
    seed: int,
    focal_prompt: str,
    opponent_prompts: Sequence[str] | None,
    work_dir: Path,
    log_dir: Path | None = None,
) -> FocalGameResult:
    """
    Play one game in ``config.game_mode``.

    ``opponent_prompts`` None → all 19 opponents use the baseline overlay.
    Otherwise length-19 list of system-prompt texts (e.g. copies of the candidate).
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    focal_overlay = write_prompt_overlay(
        focal_prompt,
        overlay_dir_for_text(work_dir / "overlays", focal_prompt, prefix="focal"),
    )

    if opponent_prompts is None:
        opponent_overlays = [config.baseline_overlay] * 19
    else:
        if len(opponent_prompts) != 19:
            raise ValueError("opponent_prompts must have length 19")
        opponent_overlays = []
        for i, text in enumerate(opponent_prompts):
            path = write_prompt_overlay(
                text,
                overlay_dir_for_text(work_dir / "overlays", text, prefix=f"opp{i}"),
            )
            opponent_overlays.append(path)

    settings = game_settings_for(config, baseline_overlay=config.baseline_overlay)
    participants = build_participants(
        config=config,
        focal_overlay=focal_overlay,
        opponent_overlays=opponent_overlays,
    )
    focal_id = config.focal_display_id

    target_log_dir = log_dir if log_dir is not None else (work_dir / "logs")
    target_log_dir.mkdir(parents=True, exist_ok=True)

    try:
        game = Game(participants=participants, settings=settings, seed=seed)
        game.enable_logging(str(target_log_dir / "game.json"), experiment="gepa")
        game.play_game(max_rounds=settings.max_rounds)
        rewards = dict(game.episode_rewards)
        focal_reward = float(rewards.get(focal_id, 0.0))
        return FocalGameResult(
            seed=seed,
            success=True,
            focal_id=focal_id,
            focal_reward=focal_reward,
            consensus_reached=game.consensus_value is not None,
            consensus_value=game.consensus_value,
            focal_target=game.targets.get(focal_id),
            rounds_played=game.round_num,
            transcript=build_game_transcript(game, focal_id=focal_id),
            log_dir=str(target_log_dir),
        )
    except Exception as exc:  # noqa: BLE001 — per-example failure → score 0
        return FocalGameResult(
            seed=seed,
            success=False,
            focal_id=focal_id,
            focal_reward=0.0,
            consensus_reached=False,
            consensus_value=None,
            focal_target=None,
            rounds_played=0,
            transcript="",
            error=str(exc),
            log_dir=str(target_log_dir),
        )


def make_temp_work_dir(prefix: str = "gepa_") -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))
