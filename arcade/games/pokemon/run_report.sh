#!/usr/bin/env bash
# Interleaved report batch (R10): alternate rounds of PER_ROUND (default 6) baseline / policy battles;
# on 429/overloaded errors set PARALLEL=3 PER_ROUND=3 and re-run the affected (invalid) battles
# so both arms see the same model-serving conditions over time.
#   ARCADE_MACHINE_ID=arcade-pokemon docker/run.sh arcade-pokemon arcade/games/pokemon/run_report.sh 10
set -uo pipefail
ROUNDS=${1:-10}; SPLIT=${2:-report}
uv sync -q --extra pokemon
for i in $(seq 1 "$ROUNDS"); do
  for arm in baseline policy; do
    echo "== round $i/$ROUNDS $arm"
    uv run -q python -m arcade.cli run --game pokemon --arm $arm --n ${PER_ROUND:-6} --parallel ${PARALLEL:-6} --split "$SPLIT" --seed $((i * 10)) 2>&1 \
      | grep --line-buffered -E "^\[pokemon|Traceback|Error"
  done
done
echo "== report batch done"
