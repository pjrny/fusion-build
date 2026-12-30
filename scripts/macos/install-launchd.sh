#!/bin/bash
# Install launchd agents on the Mac. Per-user LaunchAgents; no sudo, no inbound ports.
#
#   scripts/macos/install-launchd.sh worker    # fusion-worker-mac, every 30 s
#   scripts/macos/install-launchd.sh node1     # fusion-node1 coordinator, every 15 s
#   scripts/macos/install-launchd.sh both
set -eu
WHAT="${1:-worker}"
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
AGENTS="$HOME/Library/LaunchAgents"
mkdir -p "$AGENTS" "$HOME/Library/Logs/fusion-build"

install_one() {
  label="$1"
  src="$REPO_ROOT/scripts/macos/$label.plist"
  dst="$AGENTS/$label.plist"
  sed -e "s|__REPO_ROOT__|$REPO_ROOT|g" -e "s|__HOME__|$HOME|g" "$src" > "$dst"
  plutil -lint "$dst" >/dev/null
  launchctl bootout "gui/$(id -u)/$label" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$(id -u)" "$dst"
  launchctl enable "gui/$(id -u)/$label"
  echo "Installed and started $label ($dst)"
}

case "$WHAT" in
  worker) install_one com.pjrny.fusion-worker-mac ;;
  node1)  install_one com.pjrny.fusion-node1 ;;
  both)   install_one com.pjrny.fusion-node1; install_one com.pjrny.fusion-worker-mac ;;
  *) echo "usage: $0 [worker|node1|both]" >&2; exit 2 ;;
esac
