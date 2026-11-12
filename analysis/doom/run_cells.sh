#!/usr/bin/env bash
# run_cells.sh <split> <pv> <workers> <cells-file>
# cells-file lines: "<map> <seed> <arm>". Runs every cell with no result yet in
# results/doom/<split>/<arm>/, <workers> at a time. Idempotent and resumable; a
# claim file per cell (analysis/doom/claims/) stops two runners doing the same cell.
# Stale claims (no live container, e.g. after a suspend) are cleared by passing --clear-claims.
set -u
cd "$(dirname "$0")/../.."
SPLIT=$1 PV=$2 W=$3 CELLS=$4
mkdir -p analysis/doom/claims analysis/doom/logs
[ "${5:-}" = "--clear-claims" ] && rm -f analysis/doom/claims/"$SPLIT"-*
python3 analysis/doom/suspend_check.py "$SPLIT" >/dev/null
export SPLIT PV PACK=${PACK:-} BUDGET=${BUDGET:-} TICMIN=${TICMIN:-}
grep . "$CELLS" | xargs -P "$W" -L 1 bash -c '
  mp=$0 s=$1 arm=$2; claim=analysis/doom/claims/$SPLIT-$mp-$s-$arm
  python3 - "$SPLIT" "$mp" "$s" "$arm" <<PY && exit 0
import json,glob,sys
sp,m,s,a=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]
for f in glob.glob(f"results/doom/{sp}/{a}/*.json"):
    r=json.load(open(f))
    if r["spec"]["seed"]==s and r["spec"]["params"].get("map")==m: sys.exit(0)
sys.exit(1)
PY
  ( set -o noclobber; echo $$ > "$claim" ) 2>/dev/null || exit 0
  ARCADE_DOCKER_ARGS="${BUDGET:+-e DOOM_ACTION_BUDGET=$BUDGET -e DOOM_TIC_CAP_MIN=${TICMIN:-15}}" ARCADE_MACHINE_ID=arcade-doom docker/run.sh arcade-doom python -m arcade.cli run --game doom --arm $arm --n 1 --seed $s \
    --split $SPLIT --param map=$mp --param pv=$PV ${PACK:+--param pack=$PACK} ${BUDGET:+--param budget=$BUDGET} >> analysis/doom/logs/$SPLIT.log 2>&1
  rm -f "$claim"'
python3 analysis/doom/suspend_check.py "$SPLIT"
echo "runner finished: $SPLIT"
