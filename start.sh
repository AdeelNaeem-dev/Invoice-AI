#!/usr/bin/env bash
# Runs the API (reachable only inside the container) and the web app; stops if either one stops.
set -eu
cd /app/backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
cd /app/web
HOSTNAME=0.0.0.0 PORT="${PORT:-3000}" node server.js &
wait -n
exit 1
