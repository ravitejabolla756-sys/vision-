# Local Video Camera Testing

This guide explains how to set up local virtual RTSP streams using local development video assets for end-to-end Edge Agent testing without exposing live cameras, uploading large videos to the cloud, or checking video files into GitHub.

---

## 1. Why Videos Are Kept Local

To protect privacy and minimize cloud storage costs/bandwidth:
- Continuously streamed or heavy media files must remain entirely on the local pilot network.
- The `test videos/` directory is ignored in Git via `.gitignore` to prevent committing large binary assets.
- RTSP URLs, usernames, passwords, and connection strings must remain locally encrypted on the Edge Agent host machine.

---

## 2. Virtual RTSP Camera Architecture

Downloaded MP4 files are published to a local RTSP server using FFmpeg, simulating live CCTV camera streams:

```
[Local MP4 File]
   â†’ FFmpeg (Transcode/Loop)
     â†’ Local MediaMTX Server (RTSP on :8554)
       â†’ Edge Agent (Consume stream & perform local inference)
```

---

## 3. Step-by-Step Setup

### Step A: Start the MediaMTX Server
Ensure your Docker daemon is running, then start the MediaMTX container:
```powershell
.\scripts\start-test-rtsp-server.ps1
```
This launches a local MediaMTX container bound strictly to `127.0.0.1:8554` (never exposed publicly).

### Step B: Publish a Test Video
Publish `crowded.mp4` to the virtual stream `crowded`:
```powershell
.\scripts\publish-test-video.ps1 -VideoPath ".\test videos\crowded.mp4" -StreamName "crowded"
```
The script uses FFmpeg to transcode the video to H.264 (`-c:v libx264`), strip audio (`-an`), format to YUV420p (`-pix_fmt yuv420p`), stream over TCP (`-rtsp_transport tcp`), and continuously loop (`-stream_loop -1`).

### Step C: Verify the Stream
Verify that the stream is active using `ffprobe`:
```powershell
ffprobe -v error -show_format -show_streams rtsp://127.0.0.1:8554/crowded
```
It should output the codec (`h264`), dimensions, and stream parameters without any errors.

### Step D: Stop the MediaMTX Server
To stop the MediaMTX container:
```powershell
.\scripts\stop-test-rtsp-server.ps1
```

---

## 4. Connecting the Edge Agent

Use the Edge Agent CLI to configure and test the stream locally.

### RTSP URLs
- **Windows-host Edge Agent:** Use `rtsp://127.0.0.1:8554/crowded`
- **Docker-running Edge Agent:** Use `rtsp://host.docker.internal:8554/crowded`

### Edge Agent CLI Commands

1. **Check Pairing Status:**
   ```bash
   visionguard-edge status
   ```
2. **Synchronize Camera Configuration:**
   ```bash
   visionguard-edge sync-config
   ```
3. **List Configured Cameras:**
   ```bash
   visionguard-edge cameras
   ```
4. **Add RTSP URL to Encrypted Local Credential Storage:**
   Replace `<camera-uuid>` with the UUID of the camera fetched from the `cameras` command:
   ```bash
   visionguard-edge camera-credentials set --camera-id <camera-uuid> --url "rtsp://127.0.0.1:8554/crowded"
   ```
5. **Run Local Diagnostics:**
   ```bash
   visionguard-edge doctor
   ```
6. **Probe/Test Stream Connection:**
   ```bash
   visionguard-edge camera-test --camera-id <camera-uuid>
   ```
7. **Start the Stream Manager (Reconcile Streams):**
   ```bash
   # Read frames but do not process
   visionguard-edge streams

   # Reconcile config without reading frames
   visionguard-edge streams --no-read
   ```

---

## 5. ONNX Model Inference Note

> [!IMPORTANT]
> A prior local development run used the documented Ultralytics YOLOv8n COCO ONNX
> reference model and validated its SHA-256, tensor contract, and CPU session. The
> current Gate 1 doctor run found no configured model, so this is not current runtime
> evidence. The metadata declares AGPL-3.0; commercial deployment requires compliance
> with that licence or an appropriate commercial licence.
>
> This configuration evidence is not a road-video accuracy result. The complete
> `road.mp4` MediaMTX stream, tracking, directional-counting, event-delivery, and
> dashboard acceptance workflow must still pass on the intended runtime before an
> internal-demo or pilot-readiness claim. Speed remains unavailable until the camera
> is calibrated against known physical reference points and timestamps.
