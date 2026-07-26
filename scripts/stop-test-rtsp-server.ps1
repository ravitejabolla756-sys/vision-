# stop-test-rtsp-server.ps1
# Stop the local MediaMTX container

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ComposePath = Join-Path $ScriptDir "..\edge-agent\docker-compose.rtsp-test.yml"

Write-Host "Stopping MediaMTX test RTSP server..."
docker compose -f $ComposePath stop mediamtx
