#!/usr/bin/env bash
# Optional long-running loop around the outbound worker. No inbound ports.
# Usage: FUSION_HUB_AGENT_TOKEN=... ./scripts/linux/fusion-worker-loop.sh
set -euo pipefail
INTERVAL="${FUSION_WORKER_POLL_SECONDS:-15}"
while true; do
  python3 -m fusion_build.worker --once || true
  sleep "$INTERVAL"
done
