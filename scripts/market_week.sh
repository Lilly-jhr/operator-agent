#!/usr/bin/env bash
# Keeps the live operator connected to Sim Hours for a whole run: no sleep, and a new start if the process dies. Ctrl-C ends it.
# scripts/market_week.sh <folder> [scripted|chat] [spending limit in dollars]
set -uo pipefail
cd "$(dirname "$0")/.."
FOLDER=${1:?folder} MODEL=${2:-scripted} MAX=${3:-0.10}
[ -z "${AWAKE:-}" ] && command -v systemd-inhibit >/dev/null && AWAKE=1 exec systemd-inhibit --what=idle:sleep --why="operator run" "$0" "$@"
trap 'kill "$CHILD" 2>/dev/null; exit 0' INT TERM
while true; do
  uv run --env-file .env python -m operator_agent market --folder "$FOLDER" --model "$MODEL" --max-usd "$MAX" & CHILD=$!
  wait "$CHILD"
  echo "$(date +%T) the operator process ended ($?); starting it again"
  sleep 1
done
