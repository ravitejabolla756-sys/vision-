# run-streams-test.ps1
# Run a loop of streams reconciliation to process frames and flush events

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $ScriptDir "..\edge-agent")

$env:EDGE_AGENT_CREDENTIAL_MASTER_KEY_B64="417AxELGLCG6UwGFtZVkF3+E2dRasNhnUIop/kv4iaE="

Write-Host "Running 60 iterations of streams reconciliation loop to process frames..."
for ($i = 1; $i -le 60; $i++) {
    uv run visionguard-edge streams
    Start-Sleep -Milliseconds 200
}

Write-Host "Flushing pending edge events to backend..."
uv run visionguard-edge flush-events
