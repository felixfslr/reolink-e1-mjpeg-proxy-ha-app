FROM ghcr.io/home-assistant/base:latest

ARG BUILD_ARCH
ARG BUILD_VERSION

LABEL \
  io.hass.name="Reolink E1 MJPEG Proxy" \
  io.hass.description="Turns a Home Assistant snapshot camera into a low-FPS MJPEG stream" \
  io.hass.arch="${BUILD_ARCH}" \
  io.hass.type="app" \
  io.hass.version="${BUILD_VERSION}"

RUN apk add --no-cache python3

COPY run.sh /run.sh
COPY reolink_snapshot_mjpeg_proxy.py /app/reolink_snapshot_mjpeg_proxy.py

RUN chmod a+x /run.sh

CMD ["/run.sh"]
