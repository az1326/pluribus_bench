"""Write temporary system-prompt overlays for candidate / archive seats."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def write_prompt_overlay(text: str, dest_dir: Path) -> Path:
    """Write ``system.md`` + ``overlay.json``; return overlay path."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    system_path = dest_dir / "system.md"
    system_path.write_text(text, encoding="utf-8")
    overlay_path = dest_dir / "overlay.json"
    overlay_path.write_text(
        json.dumps({"system_template": "system.md", "vars": {}}, indent=2) + "\n",
        encoding="utf-8",
    )
    return overlay_path


def overlay_dir_for_text(root: Path, text: str, *, prefix: str = "cand") -> Path:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return root / f"{prefix}_{digest}"
