# Operator agent

A team of agents that sells for one owner: it finds teams, writes to them, answers, books calls and follows signed pilots. The owner sets the goal, the prices and the rules. The agents only propose. One piece of plain code decides what may leave, and it asks no model for an opinion.

It runs in two simulated markets: our own four weeks ([operator.py](src/operator_agent/operator.py)), and the market week of Sim Hours ([market.py](src/operator_agent/market.py)). No real person is contacted and no money moves.

## Start

```bash
uv sync
uv run python -m operator_agent run --folder run      # four simulated weeks with the scripted model, no key needed
uv run python -m operator_agent status --folder run
uv run python -m operator_agent stop --folder run     # kill switch, works from another terminal
```

Run these from the repository root: the simulated market is found there.

| To do this | Run |
|---|---|
| Record the submitted sales weeks again, with a process death in the middle (paid, about $0.06) | `MODEL=chat scripts/sales_week.sh` |
| Play the market week in Sim Hours. Restarts itself if it dies, and keeps the computer awake | `scripts/market_week.sh door/run-1 chat 0.10` |
| The same connection, only recording what arrives | `uv run --env-file .env python -m operator_agent listen --folder door/look` |
| Run the tests | `uv run pytest` |
| Run every eval ten times, safeguards on and off (free) | `uv run python -m evals.run --k 10 --label mine` |
| Test each fix of the graded runs on the code before it and on today's (free) | `uv run python -m evals.fixes --k 10` |
| Attack the real model (paid, about $0.07) | `uv run --env-file .env python -m evals.live --k 3` |
| Compare one agent with the team | `uv run python -m evals.compare` |
| Rewrite the offer and rules from the registry | `uv run python scripts/docs.py` |
| Record the memory run: a correction, a request to be forgotten, four process deaths (free, half a minute) | `uv run python scripts/memory_demo.py` |
| Record the second product and the shortened history (free, seconds) | `uv run python scripts/small_runs.py` |
| Rewrite the evidence pages from the recorded files | `uv run python scripts/evidence.py` |
| Put them into one Word file, the attachment named in CLAIMS.md | `uv run --with python-docx python scripts/evidence_doc.py out.docx` |
| Open the evidence behind every product claim | `uv run python scripts/docs.py --evidence` |

## Where to look

**[evidence/](evidence/README.md) every figure next to the record it comes from** · [ARCHITECTURE.md](ARCHITECTURE.md) how it is built and why · [CONTEXT.md](CONTEXT.md) what each agent sees · [SECURITY.md](SECURITY.md) prompt injection · [OFFER.md](OFFER.md) and [RULES.md](RULES.md) · [RESULTS.md](RESULTS.md) · [FAILURES.md](FAILURES.md) · [AUTONOMY.md](AUTONOMY.md) · [CLAIMS.md](CLAIMS.md) known gaps and a note to the owner.

## Models

| Used for | Model | Why |
|---|---|---|
| The recorded sales weeks and the live attack tests | `anthropic/claude-haiku-5.5`, through OpenRouter | A real model, with its real mistakes and its real cost |
| Evals, comparisons and tests | `scripted-1`: fixed rules in [models.py](src/operator_agent/models.py), not a language model | Free and repeatable, so a difference between two runs comes from the system |

To use a real model, copy [.env.example](.env.example) to `.env`, fill in the key, and add `--model chat`:

```bash
uv run --env-file .env python -m operator_agent run --model chat --folder run-chat
```

Any OpenAI-compatible endpoint works. The run stops when it has spent `--max-usd`, $0.50 by default.

## Credits

| Part | From |
|---|---|
| Graph, checkpoints, pause and resume | [LangGraph](https://github.com/langchain-ai/langgraph) and its SQLite saver |
| Schema checks, YAML, HTTP | jsonschema, PyYAML, httpx |
| Keeping the agent that reads outside text away from the one that acts | The dual-model idea by Simon Willison, and CaMeL (Debenedetti and others, 2025) |
| Writing the intent down before acting, then looking it up after a crash | The transactional outbox pattern |
| First registered product | Our Week 2 repository, [vdh-harness](https://github.com/Lilly-jhr/vdh-harness) |

Ours: the registries, gateway, context builder, memory, market, evals and documents. They were written with Claude Code.
