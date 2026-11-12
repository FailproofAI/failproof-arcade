#!/usr/bin/env bash
# analysis/unciv/batch_seeds.sh <arm> <split> <parallel> <pack|-> <seed...> — run exactly these seeds (Haiku 5.5; needs ANTHROPIC_API_KEY).
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p analysis/unciv/logs
ARM=$1 SPLIT=$2 PAR=$3 PACK=$4; shift 4
P=""; [ "$PACK" != "-" ] && P="--param pack=$PACK"
ARCADE_MODEL=claude-haiku-5-5 ARCADE_MACHINE_ID=arcade-unciv-$ARM \
ARCADE_DOCKER_ARGS="--name unciv-$SPLIT-$ARM${NAME_SUFFIX:-} -e UNCIV_TURNS=${UNCIV_TURNS:-60} -v arcade-uv-cache:/home/arcade/.cache/uv" \
  docker/run.sh arcade-unciv bash -c "test -z \"\${CLAUDE_CODE_OAUTH_TOKEN:-}\" && test -n \"\${ANTHROPIC_API_KEY:-}\" || { echo AUTH-CHECK-FAILED; exit 3; }; uv sync -q; printf '%s\n' $* | xargs -P $PAR -I{} uv run -q python -m arcade.cli run --game unciv --arm $ARM --n 1 --split $SPLIT --seed {} $P" \
  >> "analysis/unciv/logs/$SPLIT-$ARM.log" 2>&1
