# Reolink E1 MJPEG Proxy for Home Assistant

Home Assistant app repository for a small snapshot-to-MJPEG proxy.

This is a workaround for cameras that Home Assistant can expose as snapshot
entities, but that do not provide a native RTSP, RTMP, or ONVIF stream. It
polls Home Assistant's `camera_proxy` endpoint and exposes the latest frames as
a low-FPS MJPEG stream.

## Install

1. Open Home Assistant.
2. Go to **Settings -> Apps -> App Store**.
3. Add this repository URL:

   ```text
   https://github.com/felixfslr/reolink-e1-mjpeg-proxy-ha-app
   ```

4. Install **Reolink E1 MJPEG Proxy**.
5. Start the app.

## Endpoints

With the default port mapping:

```text
http://<home-assistant-ip>:8099/health
http://<home-assistant-ip>:8099/snapshot.jpg
http://<home-assistant-ip>:8099/camera.mjpeg
```

## HomeKit

Use the MJPEG endpoint as the FFmpeg input for the HomeKit camera stream:

```yaml
camera.kamera_1_schnappschusse_in_standardauflosung:
  name: "Kamera 1"
  stream_source: -f mjpeg -i http://098a0eae-reolink-e1-mjpeg-proxy:8099/camera.mjpeg
  support_audio: false
  max_width: 640
  max_height: 360
  max_fps: 2
  video_codec: libx264
```

This is live-ish, not real camera video. Keep FPS low.
