#!/bin/bash
# Outbound fusion worker for the Mac (agent id fusion-worker-mac). No inbound ports.
# Reads the token from ~/.hybrid-agent-gateway/tokens/fusion-worker-mac.token.
# The token is never printed or logged.
#
#   scripts/macos/fusion-worker-mac.sh            # one pass: heartbeat + any dispatched jobs
#   scripts/macos/fusion-worker-mac.sh --loop     # keep polling every FUSION_WORKER_POLL_SECONDS (default 20)
#
# Runs on the macOS system python3 (3.9): the worker and bridge use only the standard library,
# so no pip install is needed. Run it from a checkout of pjrny/fusion-build.
set -u

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TOKEN_FILE="${FUSION_WORKER_TOKEN_FILE:-$HOME/.hybrid-agent-gateway/tokens/fusion-worker-mac.token}"
LOG_DIR="$HOME/Library/Logs/fusion-build"
STATE_DIR="$HOME/Library/Application Support/fusion-build/fusion-worker-mac"

mkdir -p "$LOG_DIR" "$STATE_DIR"
cd "$REPO_ROOT" || exit 1

if [ ! -s "$TOKEN_FILE" ]; then
  echo "$(date -u +%FT%TZ) token file missing: $TOKEN_FILE" >> "$LOG_DIR/fusion-worker-mac.err.log"
  exit 2
fi

PYTHON="${FUSION_PYTHON:-}"
if [ -z "$PYTHON" ]; then
  for candidate in /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then PYTHON="$candidate"; break; fi
  done
fi

export FUSION_HUB_AGENT_ID="fusion-worker-mac"
export FUSION_HUB_AGENT_TOKEN="$(tr -d '\r\n' < "$TOKEN_FILE")"
export FUSION_HUB_BASE_URL="${FUSION_HUB_BASE_URL:-https://hybrid-agent-gateway.message-0ad.workers.dev}"
export FUSION_HUB_CHANNEL="${FUSION_HUB_CHANNEL:-general}"
export PYTHONPATH="$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}"

MODE="${1:---once}"
if [ "$MODE" = "--loop" ]; then
  exec "$PYTHON" -m fusion_build.worker --loop --interval "${FUSION_WORKER_POLL_SECONDS:-20}" \
    --store "$STATE_DIR/dedupe.json" --jobs "$STATE_DIR/jobs.json" --seen "$STATE_DIR/seen.json"
else
  exec "$PYTHON" -m fusion_build.worker --once \
    --store "$STATE_DIR/dedupe.json" --jobs "$STATE_DIR/jobs.json" --seen "$STATE_DIR/seen.json"
fi
