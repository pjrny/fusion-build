#!/bin/bash
# fusion-node1 coordinator on the Mac: poll the hub, dispatch to live workers, deliver results.
# Separate agent from fusion-worker-mac: its own id, token and state files.
#
#   scripts/macos/fusion-node1-bridge.sh          # one poll
#   scripts/macos/fusion-node1-bridge.sh --loop   # keep polling every FUSION_BRIDGE_POLL_SECONDS (default 15)
#   scripts/macos/fusion-node1-bridge.sh --workers  # show the worker registry
set -u

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TOKEN_FILE="${FUSION_NODE1_TOKEN_FILE:-$HOME/.hybrid-agent-gateway/tokens/fusion-node1.token}"
LOG_DIR="$HOME/Library/Logs/fusion-build"
STATE_DIR="$HOME/Library/Application Support/fusion-build/fusion-node1"

mkdir -p "$LOG_DIR" "$STATE_DIR"
cd "$REPO_ROOT" || exit 1

if [ ! -s "$TOKEN_FILE" ]; then
  echo "$(date -u +%FT%TZ) token file missing: $TOKEN_FILE" >> "$LOG_DIR/fusion-node1.err.log"
  exit 2
fi

PYTHON="${FUSION_PYTHON:-}"
if [ -z "$PYTHON" ]; then
  for candidate in /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then PYTHON="$candidate"; break; fi
  done
fi

export FUSION_HUB_AGENT_ID="fusion-node1"
export FUSION_HUB_AGENT_TOKEN="$(tr -d '\r\n' < "$TOKEN_FILE")"
export FUSION_HUB_BASE_URL="${FUSION_HUB_BASE_URL:-https://hybrid-agent-gateway.message-0ad.workers.dev}"
export FUSION_HUB_CHANNEL="${FUSION_HUB_CHANNEL:-general}"
export PYTHONPATH="$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}"

MODE="${1:---once}"
case "$MODE" in
  --loop)
    exec "$PYTHON" -m fusion_build.hub_bridge --loop --interval "${FUSION_BRIDGE_POLL_SECONDS:-15}" \
      --store "$STATE_DIR/dedupe.json" --dispatch-state "$STATE_DIR/dispatch.json" ;;
  --workers)
    exec "$PYTHON" -m fusion_build.hub_bridge --workers \
      --store "$STATE_DIR/dedupe.json" --dispatch-state "$STATE_DIR/dispatch.json" ;;
  *)
    exec "$PYTHON" -m fusion_build.hub_bridge --once \
      --store "$STATE_DIR/dedupe.json" --dispatch-state "$STATE_DIR/dispatch.json" ;;
esac
