# Operator agent

A team of agents that sells for one owner: it finds teams, writes to them, answers, books calls and follows signed pilots. The owner sets the goal, the prices and the rules. The agents only propose. One piece of plain code decides what may leave, and it asks no model for an opinion.

Everything here runs against a simulated market. No real person is contacted and no money moves.

## Start

```bash
uv sync
uv run python -m operator_agent run --folder run      # four simulated weeks, about 6 seconds, no key needed
uv run python -m operator_agent status --folder run
uv run python -m operator_agent stop --folder run     # kill switch, works from another terminal
```

Run these from the repository root: the simulated market is found there.

| To do this | Run |
|---|---|
| Record the submitted sales weeks again (with a process death in the middle) | `scripts/sales_week.sh` |
| Run the tests | `uv run pytest` |
| Run every eval ten times, safeguards on and off | `uv run python -m evals.run --k 10 --label mine` |
| Compare one agent with the team | `uv run python -m evals.compare` |
| Rewrite the offer and rules from the registry | `uv run python scripts/docs.py` |
| Open the evidence behind every product claim | `uv run python scripts/docs.py --evidence` |

## Where to look

[ARCHITECTURE.md](ARCHITECTURE.md) how it is built and why · [CONTEXT.md](CONTEXT.md) what each agent sees · [SECURITY.md](SECURITY.md) prompt injection · [OFFER.md](OFFER.md) and [RULES.md](RULES.md) · [RESULTS.md](RESULTS.md) · [FAILURES.md](FAILURES.md) · [AUTONOMY.md](AUTONOMY.md) · [CLAIMS.md](CLAIMS.md) known gaps and a note to the owner.

## Models

The recorded weeks use `scripted-1`: fixed rules in [models.py](src/operator_agent/models.py), not a language model. It makes runs repeatable and free, so a difference between two runs comes from the system. **It also means the results say nothing about how well a language model would write or read.** `--model chat` uses any OpenAI-compatible endpoint, set in `.env` (copy [.env.example](.env.example)) and run with `uv run --env-file .env python -m operator_agent run --model chat --folder run-chat`. It stops at `--max-usd`, $0.50 by default. Only its answer checking has been tested, against a fake server.

## Credits

| Part | From |
|---|---|
| Graph, checkpoints, pause and resume | [LangGraph](https://github.com/langchain-ai/langgraph) and its SQLite saver |
| Schema checks, YAML, HTTP | jsonschema, PyYAML, httpx |
| Keeping the agent that reads outside text away from the one that acts | The dual-model idea by Simon Willison, and CaMeL (Debenedetti and others, 2025) |
| Writing the intent down before acting, then looking it up after a crash | The transactional outbox pattern |
| First registered product | Our Week 2 repository, [vdh-harness](https://github.com/Lilly-jhr/vdh-harness) |

Ours: the registries, gateway, context builder, memory, market, evals and documents. They were written with Claude Code.
