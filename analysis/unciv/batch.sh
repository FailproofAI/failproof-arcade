#!/usr/bin/env bash
# analysis/unciv/batch.sh <arm> <split> <seed> <n> [parallel] [pack] — one batch (Haiku 5.5; needs ANTHROPIC_API_KEY in .secrets/claude.env).
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p analysis/unciv/logs
ARM=$1 SPLIT=$2 SEED=$3 N=$4 PAR=${5:-4} PACK=${6:-}
P=""; [ -n "$PACK" ] && P="--param pack=$PACK"
ARCADE_MODEL=claude-haiku-5-5 ARCADE_MACHINE_ID=arcade-unciv-$ARM \
ARCADE_DOCKER_ARGS="--name unciv-$SPLIT-$ARM -e UNCIV_TURNS=${UNCIV_TURNS:-60} -v arcade-uv-cache:/home/arcade/.cache/uv" \
  docker/run.sh arcade-unciv bash -c "test -z \"\${CLAUDE_CODE_OAUTH_TOKEN:-}\" && test -n \"\${ANTHROPIC_API_KEY:-}\" || { echo AUTH-CHECK-FAILED; exit 3; }; uv sync -q; uv run -q python -m arcade.cli run --game unciv --arm $ARM --n $N --split $SPLIT --seed $SEED --parallel $PAR $P" \
  > "analysis/unciv/logs/$SPLIT-$ARM.log" 2>&1
