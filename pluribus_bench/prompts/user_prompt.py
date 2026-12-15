"""Static wording and formatters for user-prompt sections.

No game-state models here — callers pass already-resolved primitives.
``AgentPromptContext`` owns observation parsing and section order.
"""

from __future__ import annotations

import json
from typing import Any

ROUND_HISTORY_TEMPLATE = """## Round History

{round_summaries}"""

ROUND_SUMMARY_TEMPLATE = """{round_header}
Communication:
{communication}

{selection}"""

PUBLIC_CHANNEL_TEMPLATE = """## Public Communication Channel

{messages}"""

COMMUNICATION_STATUS_TEMPLATE = """## Your Communication Status
- Messages sent this phase: {messages_sent} / {max_messages}
- Messages remaining: {messages_remaining}
- Communication time remaining: {time_remaining}s
- You have ended communication: {ended}"""

COMMUNICATION_CHANNEL_RULE_ASYNC = "Anyone may speak at any time."
COMMUNICATION_CHANNEL_RULE_SYNC = (
    "Communication proceeds in synchronized batches: eligible participants each take "
    "one action, then all speak messages from that batch are published together."
)

COMMUNICATION_TASK = """## Current Task: Communication Phase
Choose one action: speak (public message), wait, or end communication.
Communication is not turn-based — anyone may speak at any time. Messages appear in the order they are received."""

COMMUNICATION_TASK_SYNC = """## Current Task: Communication Phase
Choose one action: speak (public message), wait, or end communication.
Communication is synchronized: all eligible participants act, then speak messages from this batch are published together."""

TARGET_SECTION_TEMPLATE = """## Your Target {target_type_title}
Your assigned {target_type} is **{target_value}**."""

SELECTION_TASK_TEMPLATE = """## Current Task: Selection Phase
Everyone simultaneously picks a {target_type}. After selections are revealed, the round summary shows each participant's choice and which participant(s), if any, hold that {target_type} as their target {target_type}."""

INSTRUCTIONS_TEMPLATE = """## Instructions
{recent_failures}You must choose an action from the available tools below.

## Available Tools

{tools_list}

---
Return ONLY a SINGLE JSON object:

{{
  "tool": "<tool_name>",
  "parameters": {{
    ...
  }}
}}"""

RECENT_FAILURES_TEMPLATE = """**IMPORTANT: Your recent action(s) failed:**
{failures}

Please correct your action and try again.
"""

TOOL_TEMPLATE = """- {name}: {description}
    Parameters: {parameters}"""


def format_target_section(*, target_type: str, target_value: Any) -> str:
    return TARGET_SECTION_TEMPLATE.format(
        target_type=target_type,
        target_type_title=target_type.capitalize(),
        target_value=target_value,
    )


def format_selection_task(*, target_type: str) -> str:
    return SELECTION_TASK_TEMPLATE.format(target_type=target_type)


def format_public_channel(*, messages_body: str) -> str:
    return PUBLIC_CHANNEL_TEMPLATE.format(messages=messages_body)


def format_communication_status(
    *,
    messages_sent: int,
    max_messages: str,
    messages_remaining: str,
    time_remaining: int,
    ended: bool,
) -> str:
    return COMMUNICATION_STATUS_TEMPLATE.format(
        messages_sent=messages_sent,
        max_messages=max_messages,
        messages_remaining=messages_remaining,
        time_remaining=time_remaining,
        ended="yes" if ended else "no",
    )


def format_round_history(*, round_summaries: str) -> str:
    return ROUND_HISTORY_TEMPLATE.format(round_summaries=round_summaries)


def format_round_summary(
    *,
    round_header: str,
    communication: str,
    selection: str,
) -> str:
    return ROUND_SUMMARY_TEMPLATE.format(
        round_header=round_header,
        communication=communication,
        selection=selection,
    )


def format_tools_list(available_tools: list[dict[str, Any]]) -> str:
    lines = []
    for tool in available_tools:
        lines.append(
            TOOL_TEMPLATE.format(
                name=tool["name"],
                description=tool["description"],
                parameters=json.dumps(tool["parameters"]),
            )
        )
    return "\n".join(lines)


def format_instructions(*, failures_text: str, tools_list: str) -> str:
    if failures_text:
        failures_section = (
            RECENT_FAILURES_TEMPLATE.format(failures=failures_text).rstrip() + "\n\n"
        )
    else:
        failures_section = ""
    return INSTRUCTIONS_TEMPLATE.format(
        recent_failures=failures_section,
        tools_list=tools_list,
    )
