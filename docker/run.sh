#!/usr/bin/env bash
# docker/run.sh <image> <command...> — runs in an isolated arcade machine with the
# repo mounted at /arcade/repo (results/ and runs/ persist on the host).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"; IMG=$1; shift
mkdir -p "$REPO/runs" "$REPO/results"
# Claude credentials: .secrets/claude.env (ANTHROPIC_API_KEY=... or CLAUDE_CODE_OAUTH_TOKEN=...).
# Optional: .secrets/fp-cloud.env (FAILPROOFAI_CLOUD_TOKEN, FAILPROOFAI_CLOUD_URL) to also send runs to FailproofAI Cloud.
ENVS=(--env-file "$REPO/.secrets/claude.env")
[ -f "$REPO/.secrets/fp-cloud.env" ] && ENVS+=(--env-file "$REPO/.secrets/fp-cloud.env")
exec docker run --rm "${ENVS[@]}" \
  -e ARCADE_MACHINE_ID="${ARCADE_MACHINE_ID:-arcade-runner}" -e ARCADE_RUNS=/arcade/repo/runs \
  -e UV_PROJECT_ENVIRONMENT=/home/arcade/.venv -e ARCADE_MODEL="${ARCADE_MODEL:-claude-sonnet-5-5}" \
  ${ARCADE_DOCKER_ARGS:-} -v "$REPO:/arcade/repo" -w /arcade/repo "$IMG" "$@"
