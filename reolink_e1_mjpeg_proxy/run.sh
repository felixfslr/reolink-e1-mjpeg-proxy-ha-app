#!/usr/bin/with-contenv bashio
set -e

export HA_URL="http://supervisor/core/api"
export HA_TOKEN="${SUPERVISOR_TOKEN}"
export CAMERA_ENTITY_ID
export FPS
export WIDTH
export HEIGHT
export PORT="8099"
export BIND="0.0.0.0"
export STREAM_PATH
export LOG_LEVEL

CAMERA_ENTITY_ID="$(bashio::config 'camera_entity_id')"
FPS="$(bashio::config 'fps')"
WIDTH="$(bashio::config 'width')"
HEIGHT="$(bashio::config 'height')"
STREAM_PATH="$(bashio::config 'stream_path')"
LOG_LEVEL="$(bashio::config 'log_level')"

bashio::log.info "Starting MJPEG proxy for ${CAMERA_ENTITY_ID}"
exec python3 /app/reolink_snapshot_mjpeg_proxy.py
