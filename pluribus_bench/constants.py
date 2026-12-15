"""Run-time settings shared across the package, collected in one place.

Game rules and per-game options live in ``GameSettings`` and the batch runner's
CLI; each environment's own definitions (slots, gifts, rooms, ...) live in its
module under ``modes/``. This module imports nothing from the package, so any
module can import it.
"""

import os

# LLM calls (LiteLLM). Retries and timeout can be overridden with environment
# variables of the same name.
LLM_TEMPERATURE = 0.7
LITELLM_RETRIES = int(os.environ.get("LITELLM_RETRIES", "3"))
LITELLM_TIMEOUT = int(os.environ.get("LITELLM_TIMEOUT", "90"))

# Consecutive failed actions (LLM errors or invalid actions) before the engine
# stops asking an agent for that phase.
MAX_FAILURES = 3

# How often the engine checks whether an agent should act, in seconds. LLM
# agents are polled every LLM_AGENT_POLL_SECONDS; scripted and dummy agents, and
# the engine's own loop, every ENGINE_POLL_SECONDS (also the fastest allowed).
ENGINE_POLL_SECONDS = 0.05
LLM_AGENT_POLL_SECONDS = 0.5
