"""Structured prompt/response logging for PluribusBench agent decisions."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

from .constants import LLM_TEMPERATURE


@dataclass
class ApiMetadata:
    model: str
    temperature: float = LLM_TEMPERATURE
    max_tokens: int | None = None
    response_format: dict[str, Any] | None = field(
        default_factory=lambda: {"type": "json_object"}
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format": self.response_format,
        }


@dataclass
class PromptSnapshot:
    index: int
    agent_id: str
    phase: str
    round_num: int
    action_idx: int
    system: str
    user: str
    api_metadata: ApiMetadata | None = None
    response: str | None = None

    def filename_stem(self) -> str:
        return (
            f"{self.index:04d}_r{self.round_num}_"
            f"{self.phase}_{self.agent_id}_a{self.action_idx}"
        )


class PromptRecorder:
    def __init__(self, auto_flush_dir: str | None = None) -> None:
        self.auto_flush_dir = auto_flush_dir
        self.snapshots: list[PromptSnapshot] = []
        self._next_index = 0

    def record(
        self,
        *,
        agent_id: str,
        phase: str,
        round_num: int,
        action_idx: int,
        system: str,
        user: str,
        api_metadata: ApiMetadata | None = None,
        response: Any | None = None,
    ) -> PromptSnapshot:
        response_text: str | None = None
        if response is not None:
            response_text = (
                response
                if isinstance(response, str)
                else json.dumps(response, indent=2)
            )

        snapshot = PromptSnapshot(
            index=self._next_index,
            agent_id=agent_id,
            phase=phase,
            round_num=round_num,
            action_idx=action_idx,
            system=system,
            user=user,
            api_metadata=api_metadata,
            response=response_text,
        )
        self.snapshots.append(snapshot)
        self._next_index += 1

        if self.auto_flush_dir is not None:
            self._write_snapshot(snapshot, self.auto_flush_dir)
        return snapshot

    @staticmethod
    def _write_snapshot(snapshot: PromptSnapshot, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, f"{snapshot.filename_stem()}.md")
        lines = [
            f"# {snapshot.agent_id} — {snapshot.phase}",
            f"Round {snapshot.round_num}, action_idx {snapshot.action_idx}",
            "",
        ]
        if snapshot.api_metadata is not None:
            lines.extend(["## API", ""])
            for key, value in snapshot.api_metadata.to_dict().items():
                rendered = (
                    json.dumps(value) if isinstance(value, (dict, list)) else str(value)
                )
                lines.append(f"- {key}: {rendered}")
            lines.append("")

        lines.extend(
            [
                "## System",
                "",
                "```text",
                snapshot.system,
                "```",
                "",
                "## User",
                "",
                "```text",
                snapshot.user,
                "```",
            ]
        )
        if snapshot.response is not None:
            lines.extend(["", "## Response", "", "```json", snapshot.response, "```"])
        lines.append("")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
