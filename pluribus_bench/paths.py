"""Package and log directory locations."""

from __future__ import annotations

from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent


def package_root() -> Path:
    return _PKG_ROOT


def logs_dir() -> Path:
    """Default parent folder for batch outputs: ``pluribus_logs/`` in the repo."""
    return _PKG_ROOT.parent / "pluribus_logs"
