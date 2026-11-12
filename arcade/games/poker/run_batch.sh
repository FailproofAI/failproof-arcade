#!/usr/bin/env bash
# run_batch.sh <arm> <split> <n> [parallel] [seed0] [hands] — duplicate pairs: seeds seed0..seed0+n-1
set -uo pipefail
uv sync -q
uv run -q python -m arcade.cli run --game poker --arm "$1" --n "$3" --parallel "${4:-5}" --split "$2" --seed "${5:-0}" \
  --param hands="${6:-50}" 2>&1 | grep --line-buffered -E "^\[poker|Traceback|Error"
echo "== batch $1 $2 done"
