#!/usr/bin/env bash
# Start the local Showdown server (idempotent) and wait until it listens on :8000.
if ! curl -s -o /dev/null http://127.0.0.1:8000/; then
  cd /opt/showdown && setsid nohup node pokemon-showdown start --no-security 8000 </dev/null >/tmp/showdown.log 2>&1 &
  for _ in $(seq 1 90); do curl -s -o /dev/null http://127.0.0.1:8000/ && break; sleep 1; done
fi
curl -s -o /dev/null http://127.0.0.1:8000/ || { echo "showdown did not start"; tail -20 /tmp/showdown.log; exit 1; }
echo "[arcade] showdown up"
