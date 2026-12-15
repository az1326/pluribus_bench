"""JSON hall-of-fame for self-play GEPA (elite system prompts)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass
class ArchiveEntry:
    prompt: str
    score: float
    source: str
    created_at: str
    meta: dict[str, Any]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArchiveEntry:
        return cls(
            prompt=str(data["prompt"]),
            score=float(data.get("score", 0.0)),
            source=str(data.get("source", "")),
            created_at=str(data.get("created_at", "")),
            meta=dict(data.get("meta") or {}),
        )


class PromptArchive:
    """Append-only elite prompt store for vs-self fields."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.entries: list[ArchiveEntry] = []
        if self.path.is_file():
            self.load()

    def load(self) -> None:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        raw = data.get("entries") if isinstance(data, dict) else data
        if not isinstance(raw, list):
            raise ValueError(f"Invalid archive format at {self.path}")
        self.entries = [ArchiveEntry.from_dict(item) for item in raw]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now(UTC).isoformat(),
            "entries": [asdict(e) for e in self.entries],
        }
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def add(
        self,
        prompt: str,
        *,
        score: float,
        source: str,
        meta: dict[str, Any] | None = None,
    ) -> ArchiveEntry:
        entry = ArchiveEntry(
            prompt=prompt,
            score=float(score),
            source=source,
            created_at=datetime.now(UTC).isoformat(),
            meta=dict(meta or {}),
        )
        self.entries.append(entry)
        self.save()
        return entry

    def prompts(self) -> list[str]:
        return [e.prompt for e in self.entries]

    def contains_prompt(self, prompt: str) -> bool:
        return any(e.prompt == prompt for e in self.entries)

    def top_prompts(self, k: int) -> list[str]:
        ranked = sorted(self.entries, key=lambda e: e.score, reverse=True)
        return [e.prompt for e in ranked[: max(0, k)]]
