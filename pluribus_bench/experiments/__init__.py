"""
Batch experiment runners, rosters, and CLI entry points.

Owns multi-game batch orchestration and roster resolution. Example rosters
live in ``rosters/``.
"""

from .batch_runner import BatchGameJob, BatchGameResult, BatchRunner, build_batch_jobs
from .roster import (
    default_roster_path,
    resolve_roster,
    roster_model_counts,
)

__all__ = [
    "BatchGameJob",
    "BatchRunner",
    "BatchGameResult",
    "build_batch_jobs",
    "default_roster_path",
    "resolve_roster",
    "roster_model_counts",
]
