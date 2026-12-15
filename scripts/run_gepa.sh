#!/bin/bash
# Optimize an agent's system prompt with GEPA (requires `uv sync --extra gepa`).
#
# The candidate prompt is played by one Qwen 3.6 Flash seat against 19
# opponents and scored by that seat's reward. FIELD selects the opponents:
#   baseline      19 baseline agents
#   self_archive  a mix of baseline agents, copies of the candidate, a holdout
#                 agent and earlier high-scoring candidates
#
# Usage (from the repository root):
#   ./scripts/run_gepa.sh [FIELD] [DOMAIN]
#
# Output: pluribus_gepa/artifacts/<domain>_<field>_<timestamp>/

set -euo pipefail
cd "$(dirname "$0")/.."

FIELD="${1:-self_archive}"
DOMAIN="${2:-gift}"

# The CLI defaults are the paper's settings (150 evaluations, Claude Sonnet 5 as
# the reflection model); run `uv run python -m pluribus_gepa --help` for options.
uv run python -m pluribus_gepa "$FIELD" --domain "$DOMAIN"
