#!/bin/bash

cd "$(dirname "$0")"
set -a; source .env; set +a

[ -d .venv ] || { python -m venv .venv && .venv/bin/pip install -q discord.py; }

trap 'kill $SERVER 2>/dev/null; read -p "Press enter to continue..."' EXIT

# Only start the local model server if no cloud API_URL is set in .env
if [ -z "$API_URL" ]; then
  (cd ../llama-cpp && exec ./llama-server \
    --model "../models/$MODEL_FILE" \
    --cache-type-k q8_0 \
    --cache-type-v q8_0 \
    --context-shift \
    --parallel 1 \
    --no-ui \
    --host 127.0.0.1 \
    --port 8080) &
  SERVER=$!

  # Wait for the model to load
  until curl -sf http://127.0.0.1:8080/health >/dev/null; do
    kill -0 $SERVER 2>/dev/null || exit 1
    sleep 1
  done
fi

.venv/bin/python bot.py
