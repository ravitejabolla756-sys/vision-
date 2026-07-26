# start-test-rtsp-server.ps1
# Start the local MediaMTX container for virtual camera testing

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ComposePath = Join-Path $ScriptDir "..\edge-agent\docker-compose.rtsp-test.yml"

# Verify docker is running
docker info >$null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker daemon is not running. Please start Docker Desktop first."
    exit 1
}

Write-Host "Starting MediaMTX test RTSP server on 127.0.0.1:8554..."
docker compose -f $ComposePath up -d mediamtx

if ($LASTEXITCODE -eq 0) {
    Write-Host "MediaMTX started successfully."
} else {
    Write-Error "Failed to start MediaMTX container."
}
