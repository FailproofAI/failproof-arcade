#!/usr/bin/env bash
# Report batch vs Foul Play (FP_MS=1): one container per arm, started together, so both
# arms run interleaved in time under identical serving conditions (R10).
#   arcade/games/pokemon/run_report_fp.sh <arm> <n> [split]   (inside arcade-pokemon-fp)
set -uo pipefail
uv sync -q --extra pokemon
N=$2; SPLIT=${3:-fp-report}; CHUNK=${CHUNK:-12}
done_n() { ls results/pokemon/$SPLIT/$1 2>/dev/null | wc -l; }
# Top up in chunks until N VALID results exist (interrupted episodes are re-run).
while true; do
  valid=$(python3 - "$1" "$SPLIT" <<'PY'
import json, glob, sys
from arcade.games.pokemon.report import interrupted
n=0
for f in glob.glob(f"results/pokemon/{sys.argv[2]}/{sys.argv[1]}/*.json"):
    r=json.load(open(f)); n += bool(r["validity"]["valid"] and not interrupted(r))
print(n)
PY
)
  [ "$valid" -ge "$N" ] && break
  need=$((N - valid)); n=$(( need < CHUNK ? need : CHUNK ))
  echo "== $1: $valid/$N valid, running $n more"
  uv run -q python -m arcade.cli run --game pokemon --arm "$1" --n "$n" --parallel 6 --split "$SPLIT" \
    --param opponent=foulplay --param fp_ms=${FP_MS:-1} 2>&1 | grep --line-buffered -E "^\[pokemon|Traceback|Error"
done
echo "== report $1 done: $valid valid"
