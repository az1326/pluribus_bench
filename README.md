# PluribusBench

Code for [**PluribusBench: Can AI Agents Competently Represent Your Interests in Multi-Party Negotiations?**](https://arxiv.org/abs/2612.29306)

PluribusBench is a suite of six consensus-building environments in which up to 20 LLM
agents with different preferences negotiate in real time. The name comes from *e pluribus
unum*, "out of many, one": many agents, each representing its own principal, must reach a
single agreement. Each agent is privately assigned a target and is rewarded
for the group reaching consensus, with a bonus when the consensus matches its own target.
Each round has a real-time communication phase on a public channel followed by a
simultaneous selection phase; rewards are discounted for every round it takes to agree.

We use the benchmark to test whether agents are capable *fiduciaries* for their principals,
using two criteria: whether a population of the same agent still attains high reward
(**No Collapse**), and whether an agent obtains as much reward as possible against whatever
opponents it faces (**Best Response**).

We found that no single agent can reliably exploit exploitable opponents while avoiding systemic
collapse across all environments, and that strong models can be vulnerable to weaker opponents,
including programmatic "dumb" agents with no LLM backing. We also propose mitigation techniques
to reduce collapse and improve agent performance, such as modifying agreement thresholds and
prompt optimization via self-play.

<p align="center">
  <img src="assets/environments.png" alt="PluribusBench overview: agents negotiate in real time on a public channel, then vote; each has a private target and is rewarded for consensus, with a bonus when the consensus is (or is close to) its target." width="85%">
</p>

## Environments

| Environment (`--game-mode`) | Target | Scoring |
|---|---|---|
| `code` | a random 5-letter code | exact match |
| `integer` | an integer in a range | proximity |
| `coordinate` | a point on a grid | proximity |
| `gift` | an everyday gift item | exact match |
| `meeting` | a meeting time | proximity |
| `reservation` | a time and room | proximity |

`meeting_two_day` is a variant of `meeting` in which targets are split between Monday and
Friday and the proximity bonus only applies within the same day, used in a case study.

## Installation

Requires Python ≥ 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                 # benchmark
uv sync --extra gepa    # also install GEPA for the prompt-optimization runs
cp .env.example .env    # then add your API credentials
```

Models are called through [LiteLLM](https://github.com/BerriAI/litellm). The paper's
experiments use AWS Bedrock (GPT-5.6 Luna, Claude Haiku 4.5, Claude Opus 5.5,
GPT-6.2 Astra) and OpenRouter (Gemini 3.7 Flash, Qwen 3.6 Flash), so `.env` needs
`OPENROUTER_API_KEY` and AWS credentials. Any LiteLLM model id can be used in a roster.

## Quick start

```bash
./scripts/run_example.sh                    # gift, with one holdout agent
./scripts/run_example.sh meeting baseline   # any environment; baseline, holdout or flood
```

This runs 20 games with a mixed population of 20 agents (5 each of GPT-5.6 Luna, Claude
Haiku 4.5, Gemini 3.7 Flash and Qwen 3.6 Flash) under one of the paper's three main
conditions: all baseline agents, one strategic holdout agent, or an added agent that
floods the channel. A record of every game is written to `pluribus_logs/`.
[`scripts/README.md`](scripts/README.md) explains how to configure a run and gives the
settings for every condition and ablation in the paper.

## Prompt optimization

`pluribus_gepa/` optimizes an agent's system prompt with
[GEPA](https://github.com/gepa-ai/gepa); run it with `./scripts/run_gepa.sh` after
`uv sync --extra gepa`. The optimized prompts evaluated in the paper are
`pluribus_bench/prompts/templates/gift/system_gepa_*.md`.

## Data

The game logs from the paper's experiments are available on
[Hugging Face](https://huggingface.co/datasets/aczhu/pluribus_bench). Each game is a record in the same format the code writes, described in
[`scripts/README.md`](scripts/README.md#output-format).

## Repository structure

```
pluribus_bench/
  engine/        game loop: communication, selection, consensus detection, logging
  modes/         one class per environment (targets, validation, rewards, tools)
  models/        settings, game state, actions, events and tool schemas
  agents/        LLM agents, dummy agents and programmatic confederates
  prompts/       system/user prompt construction and prompt templates
  experiments/   batch runner, roster loading and example rosters
  llm.py         LiteLLM wrapper
  constants.py   run-time settings: LLM temperature, retries and timeout, polling
pluribus_gepa/   GEPA adapter, game evaluation and training-set expansion
scripts/         example launch scripts
assets/          figures
```

## Citation

```bibtex
@article{pluribusbench2026,
  title     = {{PluribusBench}: Can {AI} Agents Competently Represent Your Interests in Multi-Party Negotiations?},
  author    = {Zhu, Alan and Gonzalez, Joseph E.},
  journal   = {arXiv preprint arXiv:2612.29306},
  year      = {2026}
}
```

## License

Released under the [Apache License 2.0](LICENSE).
