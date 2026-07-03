# Reolink E1 MJPEG Proxy

Local Home Assistant app for Reolink E1 cameras that only expose Home Assistant
snapshot camera entities.

The app calls Home Assistant's internal camera snapshot endpoint using the
Supervisor-provided token, then exposes:

- `/snapshot.jpg` - the latest JPEG snapshot
- `/camera.mjpeg` - multipart MJPEG stream
- `/health` - JSON status

Use the MJPEG endpoint as a HomeKit `stream_source`.
