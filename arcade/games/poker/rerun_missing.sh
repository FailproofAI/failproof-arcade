#!/usr/bin/env bash
# rerun_missing.sh <arm> <split> <seed0> <seed1> [parallel] [hands] — runs only the episode seeds in [seed0, seed1)
# that have no result yet (episode seed s -> deck 1000 + s//2, swap s%2). Same frozen pack, same settings.
set -uo pipefail
uv sync -q
missing=$(python3 - "$1" "$2" "$3" "$4" <<'PY'
import glob, json, sys
arm, split, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
have = set()
for f in glob.glob(f"results/poker/{split}/{arm}/*.json"):
    m = json.load(open(f))["metrics"]; have.add(2 * (m["deck_seed"] - 1000) + m["swap"])
print(" ".join(str(s) for s in range(a, b) if s not in have))
PY
)
echo "missing $1: $missing"
printf '%s\n' $missing | xargs -r -P "${5:-6}" -I{} uv run -q python -m arcade.cli run --game poker --arm "$1" --n 1 --split "$2" \
  --seed {} --param hands="${6:-50}" 2>&1 | grep --line-buffered -E "^\[poker|Traceback|Error"
echo "== rerun $1 $2 done"
