#!/usr/bin/env bash
# Freeze the Yu-Gi-Oh! policy pack + the harness pieces that affect play: sha256 of every file, written to
# analysis/yugioh/frozen.txt. Re-run with --check to verify nothing changed before/after the report runs.
set -euo pipefail
cd "$(dirname "$0")/../.."
list() { find policies/yugioh policies/lib/yugioh -type f \( -name '*.mjs' -o -name '*.json' \) | sort;
         echo arcade/games/yugioh/env.py; echo arcade/core/agent.py; echo arcade/core/rundir.py;
         echo third_party/windbot-bridge/LlmBridge.cs; echo third_party/windbot-bridge/windbot.patch; }
if [ "${1:-}" = "--check" ]; then
  diff <(grep -v '^#' analysis/yugioh/frozen.txt) <(list | xargs sha256sum) && echo "frozen pack unchanged"
else
  { echo "# frozen $(date -u +%FT%TZ) — opponent: WindBot Rainbow; turn cap 30; model ${ARCADE_MODEL:-claude-sonnet-5-5}"; list | xargs sha256sum; } > analysis/yugioh/frozen.txt
  cat analysis/yugioh/frozen.txt
fi
