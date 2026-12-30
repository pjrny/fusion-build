# Outbound fusion worker launcher for Wolf or TESTIVAL Windows.
# No inbound ports. Token comes from the user environment, never from this file.
#
#   $env:FUSION_HUB_AGENT_ID = "fusion-worker-testival"   # or fusion-worker-wolf
#   $env:FUSION_HUB_AGENT_TOKEN = "<load from password manager>"
#   powershell -File scripts\windows\fusion-worker.ps1

$ErrorActionPreference = "Stop"
if (-not $env:FUSION_HUB_AGENT_TOKEN) {
    Write-Error "FUSION_HUB_AGENT_TOKEN is not set. Load it from a password manager; do not hardcode it."
}
if (-not $env:FUSION_HUB_AGENT_ID) {
    $env:FUSION_HUB_AGENT_ID = "fusion-worker-testival"
}
if (-not $env:FUSION_HUB_BASE_URL) {
    $env:FUSION_HUB_BASE_URL = "https://hybrid-agent-gateway.message-0ad.workers.dev"
}
python -m fusion_build.worker --once
