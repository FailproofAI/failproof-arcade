#!/usr/bin/env bash
# Boots the isolated arcade machine: marks it daemon-configured (fail-closed) and runs
# failproofaid in the foreground under this container's own HOME. Policies are evaluated
# locally; FailproofAI Cloud is optional (set FAILPROOFAI_CLOUD_TOKEN to also see runs there). No systemd here, so we are the
# supervisor — if the daemon dies, every hook denies and the run is invalid (V4).
set -euo pipefail
DAEMON_BIN=$(ls /usr/local/lib/node_modules/failproofai/node_modules/@failproofai/failproofaid-linux-*/bin/failproofaid)
LOG=$HOME/.failproofai/daemon.log
mkdir -p "$HOME/.failproofai"

if [ -n "${FAILPROOFAI_CLOUD_TOKEN:-}" ] && [ ! -s "$HOME/.failproofai/credentials.json" ]; then
  failproofai config --connect "${FAILPROOFAI_CLOUD_URL:-https://app.befailproof.ai}" \
    --token "$FAILPROOFAI_CLOUD_TOKEN" --machine-id "${ARCADE_MACHINE_ID:-arcade-runner}" \
    --machine-label "${ARCADE_MACHINE_ID:-arcade-runner}" 2>&1 | grep -v -- '--token put' || true
fi
node -e 'const p=require("path").join(process.env.HOME,".failproofai","config.json");const fs=require("fs");let c={};try{c=JSON.parse(fs.readFileSync(p,"utf8"))}catch{};c.daemon={...(c.daemon||{}),configured:true};fs.writeFileSync(p,JSON.stringify(c,null,2))'

export FAILPROOFAI_MACHINE_ID="${ARCADE_MACHINE_ID:-arcade-runner}"
"$DAEMON_BIN" >>"$LOG" 2>&1 &
for _ in $(seq 1 50); do ls "$HOME"/.failproofai/run/*.sock >/dev/null 2>&1 && break; sleep 0.2; done
ls "$HOME"/.failproofai/run/*.sock >/dev/null 2>&1 || { echo "failproofaid did not come up"; tail -20 "$LOG"; exit 1; }
echo "[arcade] failproofaid up (pid $!)"
exec "$@"
