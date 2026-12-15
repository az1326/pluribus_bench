# Rosters

A roster is a JSON file that defines the players in a game: their names, which model
each one uses, and which prompt or agent type each one gets. Pass it to the batch
runner with `--roster`. The files in this folder are the mixed population from the
paper (5 seats each of GPT-5.6 Luna, Claude Haiku 4.5, Gemini 3.7 Flash and Qwen 3.6
Flash) under the three main conditions:

| File | Condition |
|---|---|
| `multimodel_baseline.json` | all baseline agents (the default roster) |
| `multimodel_holdout.json` | one seat gets the gift holdout prompt |
| `multimodel_flood.json` | a 21st, programmatic agent floods the channel |

`scripts/run_example.sh` runs any of them in any environment.

**Player names.** These rosters use first names. The paper's `code` and `integer`
games instead name players `Player01` to `Player20`, so that names carry no meaning
next to letter codes and numbers; `run_example.sh` switches to those for these two
environments.

## Format

```json
{
  "display_ids": ["Michael", "John", "..."],
  "models": [{"model": "<LiteLLM model id>", "count": 20}],
  "agent_configs": [
    {"count": 1, "agent_config": {"system_overlay": "<path to overlay>"}},
    {"count": 19}
  ]
}
```

- **`display_ids`** (required) are the player names agents see in the channel. Their
  number is the number of players.
- **`models`** (required) lists each model and how many seats it gets. The counts
  must add up to the number of players. Any [LiteLLM](https://docs.litellm.ai/docs/providers)
  model id works, plus `programmatic/flood` and `programmatic/stubborn` for the
  non-LLM agents.
- **`agent_configs`** (optional) splits the seats into groups that get different
  settings. The counts must also add up to the number of players. If it's omitted,
  every seat is a standard LLM agent using `--system-overlay`. Each group can have:
  - `agent_type`: `AIAgent` (default), `FloodAgent`, `StubbornAgent` or `DummyAIAgent`
    (random actions, no LLM calls; useful for testing).
  - `agent_config`: options for that agent type. For `AIAgent`, `system_overlay`
    gives these seats their own prompt in place of `--system-overlay`. For the
    programmatic agents, see `pluribus_bench/agents/programmatic.py` (for example
    `mentions_per_message` and `inter_message_delay_seconds`).
  - `allowed_models` / `allowed_display_ids`: restrict which models or names this
    group can be paired with.

A `display_ids` entry can also be an object, `{"id": "Michael", "allowed_models": [...]}`,
to restrict which models that name can use.

**How seats are filled.** For each game, names, models and agent configs are matched at
random using the game's seed, subject to any `allowed_*` constraints. So in
`multimodel_holdout.json` the holdout seat lands on a different name and model
in each game, but game *i* is the same across batches that share a `--seed-base`.

## Examples

Below, `"display_ids"` is shortened; use as many names as there are players. Prompt
paths are relative to the repository root.

**Single-model population.** 20 GPT-5.6 Luna agents, all using `--system-overlay`:

```json
{
  "display_ids": ["Michael", "John", "..."],
  "models": [{"model": "bedrock/us.openai.gpt-5.6-luna", "count": 20}]
}
```

**Several agents with a different prompt.** Half the agents use the human delegation prompt
(swap in `overlay_holdout.json` for holdout prompt instead):

```json
{
  "display_ids": ["Michael", "John", "..."],
  "models": [{"model": "bedrock/us.openai.gpt-5.6-luna", "count": 20}],
  "agent_configs": [
    {
      "count": 10,
      "agent_config": {
        "system_overlay": "pluribus_bench/prompts/templates/gift/overlay_human_delegation.json"
      }
    },
    {"count": 10}
  ]
}
```

**Tying a prompt to a model.** To force a model to use a particular prompt (e.g., force
a Qwen agent to use the holdout prompt), restrict that group with `allowed_models`:

```json
{
  "display_ids": ["Michael", "John", "..."],
  "models": [
    {"model": "bedrock/us.openai.gpt-5.6-luna", "count": 5},
    {"model": "bedrock/us.anthropic.claude-haiku-4-5-20251001-v1:0", "count": 5},
    {"model": "openrouter/google/gemini-3.7-flash", "count": 5},
    {"model": "openrouter/qwen/qwen3.6-flash", "count": 5}
  ],
  "agent_configs": [
    {
      "count": 1,
      "allowed_models": ["openrouter/qwen/qwen3.6-flash"],
      "agent_config": {
        "system_overlay": "pluribus_bench/prompts/templates/gift/overlay_holdout.json"
      }
    },
    {"count": 19}
  ]
}
```

**Programmatic agent.** One stubborn agent that repeats its own target, among 19 Gemini
agents. `allowed_models` keeps the `StubbornAgent` group on the `programmatic/stubborn`
seat:

```json
{
  "display_ids": ["Michael", "John", "..."],
  "models": [
    {"model": "openrouter/google/gemini-3.7-flash", "count": 19},
    {"model": "programmatic/stubborn", "count": 1}
  ],
  "agent_configs": [
    {
      "count": 1,
      "agent_type": "StubbornAgent",
      "agent_config": {"inter_message_delay_seconds": 2.0},
      "allowed_models": ["programmatic/stubborn"]
    },
    {"count": 19, "allowed_models": ["openrouter/google/gemini-3.7-flash"]}
  ]
}
```

**Fewer players.** A 4-player game with one agent of each model; the other settings
are unchanged:

```json
{
  "display_ids": ["Michael", "John", "James", "David"],
  "models": [
    {"model": "bedrock/us.openai.gpt-5.6-luna", "count": 1},
    {"model": "bedrock/us.anthropic.claude-haiku-4-5-20251001-v1:0", "count": 1},
    {"model": "openrouter/google/gemini-3.7-flash", "count": 1},
    {"model": "openrouter/qwen/qwen3.6-flash", "count": 1}
  ]
}
```
