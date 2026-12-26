#!/usr/bin/env bash
# The recorded four weeks: runs to day 10, dies right after sending a message, restarts, finishes. Then writes memory/, traces/ and runs/.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=src:.
PY=${PY:-.venv/bin/python}
RUN=$(mktemp -d)
SEED=${SEED:-1}
OUT=${OUT:-.}                    # where memory/, traces/ and runs/ go
MODEL=${MODEL:-scripted}        # chat: a real model, with the settings from .env
[ "$MODEL" = chat ] && { set -a; . ./.env; set +a; }
mkdir -p "$OUT"
"$PY" -m operator_agent run --folder "$RUN" --seed "$SEED" --model "$MODEL" --days 10
OPERATOR_HARD_CRASH=1 "$PY" -m operator_agent run --folder "$RUN" --seed "$SEED" --model "$MODEL" --crash-at after_send && { echo "expected a crash"; exit 1; } || echo "process died as planned (exit $?)"
"$PY" -m operator_agent run --folder "$RUN" --seed "$SEED" --model "$MODEL"
"$PY" scripts/report.py "$RUN" "$OUT"
[ "$OUT" = . ] && "$PY" scripts/evidence.py        # the readable pages follow the records
rm -rf "$RUN"
