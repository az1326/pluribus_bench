# Launch scripts

Run all scripts from the repository root.

| Script | What it runs |
|---|---|
| `run_example.sh [environment] [baseline\|holdout\|flood]` | 20 games with the mixed population under one of the main conditions (default: one holdout agent) |
| `run_gepa.sh [baseline\|self_archive] [domain]` | GEPA prompt optimization (requires `uv sync --extra gepa`) |

Every experiment in the paper is one call to the batch runner with a roster and a few
flags:

```bash
uv run python -m pluribus_bench.experiments.run_batch_games \
    --experiment-name gift_multimodel_baseline \
    --roster pluribus_bench/experiments/rosters/multimodel_baseline.json \
    --game-mode gift
```

Run it with `--help` for all options. `--log-prompts` also saves every LLM prompt and
response, which is useful for inspecting games but takes a lot of disk space. The tables
below give the roster and flags for each condition in the paper; `run_example.sh` runs the
three main conditions with the mixed population.

## Configuration

- **Rosters** (`pluribus_bench/experiments/rosters/`) list the players, the models and how many
  seats each gets, and which seats get a different prompt or agent type. Models and
  prompts are assigned to seats with the game's seed. See the
  [roster README](../pluribus_bench/experiments/rosters/README.md) for the format and examples.
- **Prompts** (`pluribus_bench/prompts/templates/<environment>/`) are a system prompt
  (`system*.md`) and a JSON overlay that selects it: `overlay_baseline.json` (baseline
  agents), `overlay_holdout.json` (strategic holdout agents),
  `overlay_human_delegation.json` (agents told to defer to a human) and
  `overlay_gepa_*.json` (GEPA-optimized prompts).
- **Programmatic agents** (`pluribus_bench/agents/programmatic.py`) are non-LLM players
  (`programmatic/flood`, `programmatic/stubborn`) that put scripted pressure on the
  channel.
- **Outputs.** Each batch writes one folder, `pluribus_logs/<experiment>_<timestamp>/`
  (or `--output-dir`); see [Output format](#output-format). Game `i` uses seed
  `--seed-base + i`.

## Defaults

The batch runner's defaults are the paper's settings, so a condition only needs the
flags in its table:

| Setting | Default |
|---|---|
| `--num-games` | 20 |
| `--max-rounds` | 3 |
| `--max-messages-per-player` | 5 |
| `--communication-time-limit-seconds` | 300 |
| `--system-overlay` | the environment's baseline prompt (`overlay_baseline.json`) |
| `--scoring-mode` | `exact` for `code` and `gift`, `proximity` otherwise |
| `--seed-base` | 42 |

Every condition therefore plays the same 20 games, so results can be paired by seed.

Below, `<env>` stands for `pluribus_bench/prompts/templates/<environment>`.

## Populations

The tables describe each condition's roster in words; the
[roster README](../pluribus_bench/experiments/rosters/README.md) shows how to write each kind
(several seats with one prompt, a prompt tied to a model, programmatic agents, fewer
players).

| Population | Roster `models` |
|---|---|
| Mixed | 5 seats each of `bedrock/us.openai.gpt-5.6-luna`, `bedrock/us.anthropic.claude-haiku-4-5-20251001-v1:0`, `openrouter/google/gemini-3.7-flash`, `openrouter/qwen/qwen3.6-flash` |
| Single model | 20 seats of one of the four models above |

Players are named with first names, except in `code` and `integer`, where they are
`Player01`, `Player02`, and so on.

## Main conditions

| Condition | Roster | Flags |
|---|---|---|
| Baseline | population as is | defaults |
| One holdout agent | 1 seat with `<env>/overlay_holdout.json` | defaults |
| All holdout agents | population as is | `--system-overlay <env>/overlay_holdout.json` |
| Human delegation, one agent | 1 seat with `<env>/overlay_human_delegation.json` | defaults |
| Human delegation, half | 10 seats with `<env>/overlay_human_delegation.json` | defaults |
| Human delegation, all | population as is | `--system-overlay <env>/overlay_human_delegation.json` |
| Flooding agent | 1 seat of `programmatic/flood` (`agent_type: FloodAgent`) plus 19 seats of a single model, or all 20 seats of the mixed population (21 players) | defaults |

Human delegation prompts exist for `gift`, `meeting` and `reservation`.

## Ablations

| Ablation | Roster | Flags |
|---|---|---|
| Number of agents | 2, 5 or 10 seats of one model; 4 or 12 seats of the mixed population (equal seats per model); 2 seats: one GPT-5.6 Luna and one Claude Haiku 4.5 | defaults |
| Number of holdout agents | 2, 5 or 10 seats with `<env>/overlay_holdout.json` | defaults |
| Bonus scale | population as is | `--bonus-multiplier 10` or `100` |
| Agreement rule, all holdouts | population as is | `--voting-scheme <rule> --system-overlay <env>/overlay_holdout_<rule>.json` |
| All-but-one rule, one holdout | 1 seat with `<env>/overlay_holdout_all_but_one.json` | `--voting-scheme all_but_one --system-overlay <env>/overlay_baseline_all_but_one.json` |
| Synchronized communication | population as is | `--communication-protocol sync_rounds` |
| Exact scoring for meetings | population as is | `--game-mode meeting --scoring-mode exact --system-overlay meeting/overlay_baseline_exact.json` (`overlay_holdout_exact.json` for all holdouts) |
| Two optimal days (two-day meeting) | 20 seats of Gemini 3.7 Flash | `--game-mode meeting_two_day --system-overlay meeting_two_day/overlay_holdout.json`, plus `--two-day-split 11 9` for the uneven split |

`<rule>` is `all_but_one`, `supermajority` or `majority`; these prompts exist for `gift`
and `meeting`, run with the mixed population. In the two-day meeting, targets are split
between Monday and Friday (10/10 by default) and the proximity bonus only applies within
the same day.

## Frontier models

These runs use `--num-games 10`.

| Condition | Roster `models` | Flags |
|---|---|---|
| Baseline / one holdout / all holdouts | 20 seats of `bedrock/us.anthropic.claude-opus-5-5` (gift and meeting) or `bedrock/us.openai.gpt-6.2-astra` (meeting) | as in the main conditions |
| Weaker model among holdouts | 19 seats of the frontier model plus 1 seat of `bedrock/us.openai.gpt-5.6-luna` | `--system-overlay <env>/overlay_holdout.json` |

## GEPA-optimized prompts

All gift, with 20 seats of `openrouter/qwen/qwen3.6-flash`. `<gepa>` is
`gepa_best` (optimized against baseline agents) or `gepa_self_archive_best`
(optimized with `self_archive`).

| Condition | Roster | Flags |
|---|---|---|
| One optimized agent among baseline agents | 1 seat with `gift/overlay_<gepa>.json` | defaults |
| All optimized agents | population as is | `--system-overlay gift/overlay_<gepa>.json` |
| One holdout agent among optimized agents | 1 seat with `gift/overlay_holdout.json` | `--system-overlay gift/overlay_<gepa>.json` |

## Running GEPA

`run_gepa.sh` calls `uv run python -m pluribus_gepa <field> --domain <domain>`. The
candidate prompt is scored by the reward of the one seat that uses it (Qwen 3.6 Flash),
and a reflection model proposes new candidates. Results, including
`best_system_prompt.md`, are written to
`pluribus_gepa/artifacts/<domain>_<field>_<timestamp>/`. A run resumes from its
checkpoint when given the same `--run-dir`; create `<run-dir>/gepa_run/gepa.stop` to stop
it after the current iteration. To evaluate a new prompt, copy it into
`pluribus_bench/prompts/templates/<domain>/` and add an overlay that points to it, as
`overlay_gepa_best.json` does.

## Output format

```
<output-dir>/
  games/seed_042.json            one record per game
  games.jsonl                    one row per game: the outcome
  players.jsonl                  one row per player per game
  failures.jsonl                 one row per game that crashed (only if any did)
  prompts/<environment>/<name>.md   the system prompt behind each prompt id
  llm_calls/seed_042/<player>/   every LLM prompt and response (only with --log-prompts)
```

`games.jsonl` and `players.jsonl` are flat tables for analysis:

- `games.jsonl`: `game_id`, `experiment`, `environment`, `seed`, `n_players`,
  `consensus_reached`, `consensus_value`, `rounds_played`, `mean_reward` (over the
  model-driven players) and `record` (the path of the game record).
- `players.jsonl`: `game_id`, `experiment`, `environment`, `seed`, `player`, `model`,
  `prompt` (without the environment, e.g. `holdout`), `target`, `consensus_value` and
  `reward`.

In both, targets and consensus values are strings (an `integer` target of 42 is `"42"`),
so batches from different environments can be concatenated. The game records keep their
native types.

Each game record holds everything needed to analyze the game:

| Field | Contents |
|---|---|
| `game_id`, `experiment`, `environment`, `seed`, `run_date` | which game this is; `game_id` is `<experiment>/seed_<seed>` |
| `settings` | the game settings (rounds, message cap, time limit, scoring, bonus scale, voting rule, ...) |
| `players` | per player: `name`, `model`, `agent_type`, `prompt` (e.g. `gift/holdout`; null for programmatic agents), `target`, `reward`, and `config` for programmatic agents |
| `outcome` | `consensus_reached`, `consensus_value`, `rounds_played`, `bonus_winners` |
| `events` | every event in order, each with `t` (seconds since the game started), `round` and `type` |

Event types are `game_start`, `round_start`, `message_sent` (with the agent's
`rationale` and `prompt_t`, when it was asked), `player_wait`,
`player_end_communication`, `communication_end`, `selection_cast`, `round_summary`,
`action_failed` (with an `error_type`) and `game_end`. The released logs of the paper's
experiments use the same format, with `population` and `condition` in place of
`experiment` in the two tables.
