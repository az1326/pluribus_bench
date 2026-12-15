#!/bin/bash
# Run one batch of PluribusBench games with the mixed population: 5 agents
# each of GPT-5.6 Luna, Claude Haiku 4.5, Gemini 3.7 Flash and Qwen 3.6 Flash.
#
# Usage (from the repository root):
#   ./scripts/run_example.sh [GAME_MODE] [CONDITION]
#
# GAME_MODE is one of code, integer, coordinate, gift, meeting, reservation
# (default: gift). CONDITION picks one of the example rosters in
# pluribus_bench/experiments/rosters/:
#   baseline   all baseline agents
#   holdout    one randomly chosen seat per game is a strategic holdout agent
#              (default)
#   flood      a 21st, programmatic agent floods the channel
#
# The batch runner's defaults match the paper (20 games, 3 rounds, 5 messages
# per agent, the environment's baseline prompt and scoring); run it with --help
# for all options.

set -euo pipefail
cd "$(dirname "$0")/.."

GAME_MODE="${1:-gift}"
CONDITION="${2:-holdout}"
case "$CONDITION" in
  baseline|holdout|flood) ;;
  *) echo "CONDITION must be baseline, holdout or flood" >&2; exit 1 ;;
esac

# Write a copy of the roster for this environment: point the holdout seat at
# this environment's holdout prompt, and name players Player01, Player02, ...
# in code and integer, as in the paper.
ROSTER="$(mktemp)"
trap 'rm -f "$ROSTER"' EXIT
uv run python - "pluribus_bench/experiments/rosters/multimodel_${CONDITION}.json" \
  "$GAME_MODE" "$ROSTER" <<'EOF'
import json
import sys
from pathlib import Path

src, game_mode, dst = sys.argv[1:]
text = Path(src).read_text().replace("templates/gift/", f"templates/{game_mode}/")
roster = json.loads(text)
if game_mode in ("code", "integer"):
    n = len(roster["display_ids"])
    roster["display_ids"] = [f"Player{i:02d}" for i in range(1, n + 1)]
Path(dst).write_text(json.dumps(roster))
EOF

uv run python -m pluribus_bench.experiments.run_batch_games \
  --experiment-name "${GAME_MODE}_multimodel_${CONDITION}" \
  --roster "$ROSTER" \
  --game-mode "$GAME_MODE" \
  --max-concurrent-games 2
