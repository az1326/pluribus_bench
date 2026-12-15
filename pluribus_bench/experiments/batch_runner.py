"""Run multiple PluribusBench games with bounded concurrency.

A batch writes one folder::

    <output_dir>/
      games/seed_042.json            one game record per game (engine/game_record.py)
      games.jsonl                    one row per game: the outcome, in seed order
      players.jsonl                  one row per player per game: model, prompt, target, reward
      failures.jsonl                 one row per game that crashed (only if any did)
      prompts/<env>/<name>.md        the system prompt behind each prompt id
      llm_calls/seed_042/<player>/   every LLM prompt and response (--log-prompts)
"""

from __future__ import annotations

import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..engine.game import Game
from ..engine.game_record import game_id, game_row, player_rows, system_prompts
from ..models.game_settings import GameSettings
from .roster import SeatSpec, build_agent_from_seat, resolve_roster


@dataclass(frozen=True)
class BatchGameJob:
    game_index: int
    seed: int
    settings: GameSettings
    participant_assignments: tuple[SeatSpec, ...]

    @property
    def name(self) -> str:
        return f"seed_{self.seed:03d}"


@dataclass
class BatchGameResult:
    game_index: int
    seed: int
    success: bool
    record: dict[str, Any] | None = None
    error: str | None = None
    prompts: dict[str, str] = field(default_factory=dict)


class BatchRunner:
    def __init__(
        self,
        *,
        output_dir: str | Path,
        experiment_name: str,
        max_concurrent_games: int = 1,
        log_prompts: bool = False,
    ):
        if max_concurrent_games < 1:
            raise ValueError("max_concurrent_games must be at least 1")
        self.output_dir = Path(output_dir)
        self.experiment_name = experiment_name
        self.max_concurrent_games = max_concurrent_games
        self.log_prompts = log_prompts

    def _run_single_job(self, job: BatchGameJob) -> BatchGameResult:
        try:
            participants = [
                build_agent_from_seat(seat) for seat in job.participant_assignments
            ]
            game = Game(participants=participants, settings=job.settings, seed=job.seed)
            game.enable_logging(
                str(self.output_dir / self._record_path(job)),
                experiment=self.experiment_name,
                llm_calls_dir=(
                    str(self.output_dir / "llm_calls" / job.name)
                    if self.log_prompts
                    else None
                ),
            )
            game.play_game(max_rounds=job.settings.max_rounds)
            if game.record is None:
                raise RuntimeError("game ended without writing its record")
            return BatchGameResult(
                game_index=job.game_index,
                seed=job.seed,
                success=True,
                record=game.record,
                prompts=system_prompts(game),
            )
        except Exception as exc:
            # The traceback goes to the console only: it contains local paths.
            print(
                f"[Batch] Game {job.name} failed:\n{traceback.format_exc()}",
                file=sys.stderr,
                flush=True,
            )
            return BatchGameResult(
                game_index=job.game_index,
                seed=job.seed,
                success=False,
                error=f"{type(exc).__name__}: {exc}",
            )

    @staticmethod
    def _record_path(job: BatchGameJob) -> str:
        return f"games/{job.name}.json"

    @staticmethod
    def _report(job: BatchGameJob, total: int, result=None) -> None:
        if result is None:
            print(f"[Batch] Starting game {job.game_index + 1}/{total}: {job.name}")
            return
        status = "ok" if result.success else "failed"
        print(
            f"[Batch] Finished game {job.game_index + 1}/{total}: {job.name} ({status})",
            flush=True,
        )

    def run(self, jobs: list[BatchGameJob]) -> list[BatchGameResult]:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        results: list[BatchGameResult] = []
        total = len(jobs)
        if self.max_concurrent_games == 1:
            for job in jobs:
                self._report(job, total)
                result = self._run_single_job(job)
                self._report(job, total, result)
                results.append(result)
        else:
            with ThreadPoolExecutor(max_workers=self.max_concurrent_games) as executor:
                futures = {}
                for job in jobs:
                    self._report(job, total)
                    futures[executor.submit(self._run_single_job, job)] = job
                for future in as_completed(futures):
                    result = future.result()
                    self._report(futures[future], total, result)
                    results.append(result)

        results.sort(key=lambda result: result.game_index)
        jobs_by_index = {job.game_index: job for job in jobs}
        done = [r for r in results if r.success]
        _write_jsonl(
            self.output_dir / "games.jsonl",
            [
                game_row(
                    r.record, record_path=self._record_path(jobs_by_index[r.game_index])
                )
                for r in done
            ],
        )
        _write_jsonl(
            self.output_dir / "players.jsonl",
            [row for r in done for row in player_rows(r.record)],
        )
        failures = [
            {
                "game_id": game_id(self.experiment_name, r.seed),
                "seed": r.seed,
                "error": r.error,
            }
            for r in results
            if not r.success
        ]
        if failures:
            _write_jsonl(self.output_dir / "failures.jsonl", failures)
        prompts: dict[str, str] = {}
        for result in results:
            prompts.update(result.prompts)
        for pid, text in sorted(prompts.items()):
            path = self.output_dir / "prompts" / f"{pid}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return results


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def build_batch_jobs(
    *,
    num_games: int,
    settings: GameSettings,
    seed_base: int,
    roster_path: str | Path,
) -> list[BatchGameJob]:
    """Game ``i`` uses seed ``seed_base + i`` and a roster resolved with that seed."""
    return [
        BatchGameJob(
            game_index=game_index,
            seed=seed_base + game_index,
            settings=settings,
            participant_assignments=resolve_roster(
                roster_path, seed=seed_base + game_index
            ),
        )
        for game_index in range(num_games)
    ]
