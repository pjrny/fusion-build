# Registers a current-user scheduled task that polls the hub outbound.
# Does not open firewall ports. Does not store the token in the task XML.
#
#   powershell -File scripts\windows\install-scheduled-task.ps1 -WorkerId fusion-worker-wolf
#
# Set FUSION_HUB_AGENT_TOKEN in the user environment before the task runs.

param(
    [string]$WorkerId = "fusion-worker-testival",
    [string]$RepoRoot = (Resolve-Path "$PSScriptRoot\..\..").Path
)

$ErrorActionPreference = "Stop"
$script = Join-Path $RepoRoot "scripts\windows\fusion-worker.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -File `"$script`"" -WorkingDirectory $RepoRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration ([TimeSpan]::MaxValue)
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "FusionBuildWorker-$WorkerId" -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
Write-Output "Registered scheduled task FusionBuildWorker-$WorkerId. Token must already be in the user environment as FUSION_HUB_AGENT_TOKEN."
