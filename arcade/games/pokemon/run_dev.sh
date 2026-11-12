#!/usr/bin/env bash
# Dev batch vs Foul Play: run_dev.sh <arm> <split> <n> [parallel]
set -uo pipefail
uv sync -q --extra pokemon
uv run -q python -m arcade.cli run --game pokemon --arm "$1" --n "$3" --parallel "${4:-6}" --split "$2" \
  --param opponent=foulplay --param fp_ms=${FP_MS:-1000} 2>&1 | grep --line-buffered -E "^\[pokemon|Traceback|Error"
echo "== dev batch $1 $2 done"
