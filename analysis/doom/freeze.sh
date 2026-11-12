#!/usr/bin/env bash
# freeze.sh <pack-dir-name> <out> : hash the pack (policies + its lib) and the env (R6).
set -euo pipefail
cd "$(dirname "$0")/../.."
PACK=${1:-doom}; OUT=${2:-analysis/doom/frozen.txt}
{
  echo "# frozen $(date -u +%Y-%m-%dT%H:%M:%SZ) pack=policies/$PACK — report runs must match these hashes"
  find "policies/$PACK" -type f -name '*.mjs' | sort | xargs sha256sum
  sha256sum arcade/games/doom/env.py
  echo "# pack digest: $(find "policies/$PACK" -type f -name '*.mjs' | sort | xargs cat | sha256sum | cut -d' ' -f1)"
} > "$OUT"
cat "$OUT"
