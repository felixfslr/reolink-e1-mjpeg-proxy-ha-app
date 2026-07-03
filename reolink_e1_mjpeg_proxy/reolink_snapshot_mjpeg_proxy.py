#!/usr/bin/env python3
"""
Tiny Home Assistant snapshot-to-MJPEG proxy.

This is intended for cameras that Home Assistant can expose as snapshots but
that do not provide a native RTSP/ONVIF stream. It polls HA's camera_proxy
endpoint and republishes the frames as multipart MJPEG for FFmpeg/HomeKit.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional


LOG = logging.getLogger("snapshot-mjpeg-proxy")


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be a number, got {raw!r}") from exc


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


@dataclass(frozen=True)
class Config:
    ha_url: str
    ha_token: str
    camera_entity_id: str
    bind: str
    port: int
    stream_path: str
    fps: float
    width: Optional[int]
    height: Optional[int]
    snapshot_timeout: float
    boundary: str
    user_agent: str
    cache_bust: bool

    @classmethod
    def from_env(cls) -> "Config":
        token = os.environ.get("HA_TOKEN", "")
        if not token:
            raise SystemExit("HA_TOKEN is required.")

        fps = _env_float("FPS", 1.0)
        if fps <= 0:
            raise SystemExit("FPS must be greater than 0")

        width = _env_int("WIDTH", 0) or None
        height = _env_int("HEIGHT", 0) or None
        stream_path = _env("STREAM_PATH", "/camera.mjpeg")
        if not stream_path.startswith("/"):
            stream_path = "/" + stream_path

        return cls(
            ha_url=_env("HA_URL", "http://supervisor/core/api").rstrip("/"),
            ha_token=token,
            camera_entity_id=_env(
                "CAMERA_ENTITY_ID",
                "camera.kamera_1_schnappschusse_in_standardauflosung",
            ),
            bind=_env("BIND", "0.0.0.0"),
            port=_env_int("PORT", 8099),
            stream_path=stream_path,
            fps=fps,
            width=width,
            height=height,
            snapshot_timeout=_env_float("SNAPSHOT_TIMEOUT", 8.0),
            boundary=_env("BOUNDARY", "frame"),
            user_agent=_env("USER_AGENT", "ha-snapshot-mjpeg-proxy/1.0"),
            cache_bust=_env("CACHE_BUST", "1").lower() not in {"0", "false", "no"},
        )


class SnapshotSource:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._lock = threading.Lock()
        self._last_frame: Optional[bytes] = None
        self._last_content_type = "image/jpeg"
        self._last_fetch_at = 0.0
        self._last_error: Optional[str] = None

    def _snapshot_url(self) -> str:
        entity = urllib.parse.quote(self.config.camera_entity_id, safe="")
        query: dict[str, str] = {}
        if self.config.width:
            query["width"] = str(self.config.width)
        if self.config.height:
            query["height"] = str(self.config.height)
        if self.config.cache_bust:
            query["_"] = str(int(time.time() * 1000))

        suffix = ""
        if query:
            suffix = "?" + urllib.parse.urlencode(query)

        return f"{self.config.ha_url}/camera_proxy/{entity}{suffix}"

    def _fetch_snapshot(self) -> tuple[bytes, str]:
        request = urllib.request.Request(
            self._snapshot_url(),
            headers={
                "Authorization": f"Bearer {self.config.ha_token}",
                "Accept": "image/jpeg,image/*",
                "User-Agent": self.config.user_agent,
            },
        )
        with urllib.request.urlopen(request, timeout=self.config.snapshot_timeout) as response:
            content_type = response.headers.get("Content-Type", "image/jpeg").split(";")[0]
            body = response.read()

        if not body:
            raise RuntimeError("Home Assistant returned an empty snapshot")
        if not content_type.startswith("image/"):
            raise RuntimeError(f"Home Assistant returned {content_type}, expected image/*")

        return body, content_type

    def get_frame(self, *, force: bool = False) -> tuple[bytes, str]:
        interval = 1.0 / self.config.fps
        now = time.monotonic()

        with self._lock:
            if not force and self._last_frame is not None and now - self._last_fetch_at < interval:
                return self._last_frame, self._last_content_type

            try:
                frame, content_type = self._fetch_snapshot()
            except (urllib.error.URLError, TimeoutError, RuntimeError, OSError) as exc:
                self._last_error = str(exc)
                if self._last_frame is not None:
                    LOG.warning("Snapshot fetch failed, reusing last frame: %s", exc)
                    return self._last_frame, self._last_content_type
                raise

            self._last_frame = frame
            self._last_content_type = content_type
            self._last_fetch_at = time.monotonic()
            self._last_error = None
            return frame, content_type

    def status(self) -> dict[str, object]:
        with self._lock:
            return {
                "camera_entity_id": self.config.camera_entity_id,
                "fps": self.config.fps,
                "width": self.config.width,
                "height": self.config.height,
                "has_frame": self._last_frame is not None,
                "last_fetch_age_seconds": None
                if not self._last_fetch_at
                else round(time.monotonic() - self._last_fetch_at, 3),
                "last_error": self._last_error,
            }


class Handler(BaseHTTPRequestHandler):
    server: "ProxyServer"

    def log_message(self, fmt: str, *args: object) -> None:
        LOG.info("%s - %s", self.address_string(), fmt % args)

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self._handle_index()
        elif parsed.path == "/health":
            self._handle_health()
        elif parsed.path == "/snapshot.jpg":
            self._handle_snapshot()
        elif parsed.path == self.server.config.stream_path:
            self._handle_mjpeg()
        else:
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def _handle_index(self) -> None:
        body = (
            "Home Assistant snapshot MJPEG proxy\n\n"
            f"MJPEG: {self.server.config.stream_path}\n"
            "Snapshot: /snapshot.jpg\n"
            "Health: /health\n"
        ).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_health(self) -> None:
        payload = self.server.source.status()
        payload["ok"] = payload["last_error"] is None
        body = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self.send_response(HTTPStatus.OK if payload["ok"] else HTTPStatus.SERVICE_UNAVAILABLE)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_snapshot(self) -> None:
        try:
            frame, content_type = self.server.source.get_frame(force=True)
        except Exception as exc:  # pragma: no cover - defensive HTTP boundary
            LOG.exception("Snapshot request failed")
            self.send_error(HTTPStatus.BAD_GATEWAY, str(exc))
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Content-Length", str(len(frame)))
        self.end_headers()
        self.wfile.write(frame)

    def _handle_mjpeg(self) -> None:
        boundary = self.server.config.boundary
        interval = 1.0 / self.server.config.fps

        self.send_response(HTTPStatus.OK)
        self.send_header("Age", "0")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={boundary}")
        self.end_headers()

        while not self.server.stopping.is_set():
            started = time.monotonic()
            try:
                frame, content_type = self.server.source.get_frame(force=True)
                part_header = (
                    f"--{boundary}\r\n"
                    f"Content-Type: {content_type}\r\n"
                    f"Content-Length: {len(frame)}\r\n"
                    "\r\n"
                ).encode("ascii")
                self.wfile.write(part_header)
                self.wfile.write(frame)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception as exc:  # pragma: no cover - keeps stream alive
                LOG.warning("MJPEG frame failed: %s", exc)

            elapsed = time.monotonic() - started
            time.sleep(max(0.0, interval - elapsed))


class ProxyServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, config: Config, source: SnapshotSource) -> None:
        super().__init__((config.bind, config.port), Handler)
        self.config = config
        self.source = source
        self.stopping = threading.Event()


def main() -> int:
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    if log_level == "NOTICE":
        log_level = "INFO"
    elif log_level == "FATAL":
        log_level = "CRITICAL"

    logging.basicConfig(
        level=log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = Config.from_env()
    source = SnapshotSource(config)
    server = ProxyServer(config, source)

    def _stop(signum: int, _frame: object) -> None:
        LOG.info("Received signal %s, stopping", signum)
        server.stopping.set()
        server.shutdown()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    LOG.info(
        "Serving %s from %s on http://%s:%s%s",
        config.camera_entity_id,
        config.ha_url,
        config.bind,
        config.port,
        config.stream_path,
    )
    server.serve_forever()
    server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
