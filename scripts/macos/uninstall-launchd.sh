#!/bin/bash
# Remove launchd agents installed by install-launchd.sh. Does not delete tokens or state.
#
#   scripts/macos/uninstall-launchd.sh [worker|node1|both]   (default: both)
set -u
WHAT="${1:-both}"
AGENTS="$HOME/Library/LaunchAgents"

remove_one() {
  label="$1"
  launchctl bootout "gui/$(id -u)/$label" >/dev/null 2>&1 || true
  rm -f "$AGENTS/$label.plist"
  echo "Removed $label"
}

case "$WHAT" in
  worker) remove_one com.pjrny.fusion-worker-mac ;;
  node1)  remove_one com.pjrny.fusion-node1 ;;
  both)   remove_one com.pjrny.fusion-worker-mac; remove_one com.pjrny.fusion-node1 ;;
  *) echo "usage: $0 [worker|node1|both]" >&2; exit 2 ;;
esac
