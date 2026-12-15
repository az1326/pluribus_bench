"""LLM interface for PluribusBench game AI agents."""

from __future__ import annotations

import json
from typing import Any

import litellm
from dotenv import load_dotenv

from .constants import LITELLM_RETRIES, LITELLM_TIMEOUT, LLM_TEMPERATURE
from .models.exceptions import LLMException

load_dotenv()
litellm.drop_params = True
litellm.suppress_debug_info = True


def _parse_json_response(response: str) -> Any:
    """Parse JSON from an LLM response, tolerating markdown fences."""
    cleaned = response.strip()
    if "```" in cleaned:
        parts = cleaned.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            if part.startswith("{") or part.startswith("["):
                cleaned = part
                break

    start = cleaned.find("{")
    end = cleaned.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(cleaned[start:end])

    return json.loads(cleaned)


def _temperature_for_call(model: str, temperature: float) -> float | None:
    """Return LiteLLM temperature, or None to omit the parameter entirely."""
    if isinstance(model, str):
        lower = model.lower()
        # GPT-5.6 Luna rejects any temperature field; GPT-6.x also uses the
        # model default so all GPT runs are sampled the same way.
        if "gpt-5.6-luna" in lower or "gpt-6" in lower:
            return None
        # Other GPT-5 family models only accept temperature=1.0.
        if "gpt-5" in lower:
            return 1.0
    return temperature


def call_llm(
    model: str,
    messages: list[dict[str, str]],
    temperature: float = LLM_TEMPERATURE,
    max_tokens: int | None = None,
    response_format: dict[str, Any] | None = None,
    num_retries: int = LITELLM_RETRIES,
) -> str:
    completion_kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "response_format": response_format,
        "num_retries": num_retries,
        "timeout": LITELLM_TIMEOUT,
    }
    effective_temp = _temperature_for_call(model, temperature)
    if effective_temp is not None:
        completion_kwargs["temperature"] = effective_temp

    try:
        resp = litellm.completion(**completion_kwargs)
    except Exception as exc:
        raise LLMException(f"LiteLLM call failed for model {model}: {exc}") from exc

    if not resp.choices:
        raise LLMException(f"No choices returned from model {model}")

    content = resp.choices[0].message.content
    if not content:
        finish_reason = getattr(resp.choices[0], "finish_reason", "unknown")
        raise LLMException(
            f"No response from model {model}. Stop reason: {finish_reason}"
        )

    return content


def call_llm_json(
    model: str,
    messages: list[dict[str, str]],
    temperature: float = LLM_TEMPERATURE,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    response = call_llm(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )

    try:
        parsed = _parse_json_response(response)
        if isinstance(parsed, dict):
            return parsed

        if (
            isinstance(parsed, list)
            and len(parsed) == 1
            and isinstance(parsed[0], dict)
        ):
            return parsed[0]

        raise LLMException(
            f"Expected JSON object from LLM, got {type(parsed).__name__}: {parsed}"
        )
    except json.JSONDecodeError as e:
        raise LLMException(
            f"Failed to parse LLM response as JSON: {e}. Response: {response[:200]}"
        ) from e
