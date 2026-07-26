[CmdletBinding()]
param (
    [Parameter(Mandatory=$true)]
    [string]$VideoPath,

    [Parameter(Mandatory=$true)]
    [string]$StreamName
)

# Resolve full path to the video to avoid issues with spaces and relative paths
$ResolvedPath = Resolve-Path $VideoPath -ErrorAction SilentlyContinue
if (-not $ResolvedPath) {
    Write-Error "Video file not found at: $VideoPath"
    exit 1
}
$VideoFullPath = $ResolvedPath.Path

# Verify ffmpeg is available
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Error "ffmpeg was not found in your PATH. Please install FFmpeg and add it to your PATH."
    exit 1
}

$RtspUrl = "rtsp://127.0.0.1:8554/$StreamName"
Write-Host "Publishing '$VideoFullPath' to '$RtspUrl'..."
Write-Host "Press Ctrl+C to stop streaming."

# Loop continuously, real-time playback, H.264, no audio, yuv420p, TCP transport, ultrafast preset
ffmpeg -re -stream_loop -1 -i "$VideoFullPath" -an -c:v libx264 -preset ultrafast -tune zerolatency -pix_fmt yuv420p -f rtsp -rtsp_transport tcp "$RtspUrl"
