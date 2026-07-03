# Reolink E1 MJPEG Proxy

## Configuration

Default settings:

```yaml
camera_entity_id: camera.kamera_1_schnappschusse_in_standardauflosung
fps: 1.0
width: 640
height: 360
stream_path: /camera.mjpeg
log_level: info
```

Keep `fps` low. The source is a snapshot camera, not native video.

## URLs

After installing and starting the app:

```text
http://<home-assistant-ip>:8099/health
http://<home-assistant-ip>:8099/snapshot.jpg
http://<home-assistant-ip>:8099/camera.mjpeg
```

## HomeKit

Add this to the matching `entity_config` entry:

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

Also exclude the high-resolution snapshot camera from HomeKit so Apple Home
does not open the wrong accessory:

```yaml
exclude_entities:
  - camera.kamera_1_schnappschusse_in_hochauflosung
```
