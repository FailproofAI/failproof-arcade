#!/usr/bin/env bash
# Starts the EDOPro duel server (Multirole) as a sidecar on the arcade-ygo network.
# Pinned image digest; card scripts/databases sync from Project Ignis on first start.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
docker network create arcade-ygo >/dev/null 2>&1 || true
if ! docker ps --format '{{.Names}}' | grep -qx multirole; then
  docker rm -f multirole >/dev/null 2>&1 || true
  docker run -d --name multirole --network arcade-ygo --restart unless-stopped \
    -v arcade-ygo-sync:/multirole/sync -v arcade-ygo-replays:/multirole/replays \
    -v "$HERE/multirole-config.json:/multirole/config.json:ro" dyxel/multirole@sha256:09fd81f2db69a6cfcb9ec23bec57a69ae8bd880364e1012462a52aee46781e50 >/dev/null
fi
until docker logs multirole 2>&1 | grep -q "Setting up signal handling"; do sleep 2; done
echo "multirole up"
