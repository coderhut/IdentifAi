from __future__ import annotations

import asyncio
import logging
import time
from urllib.parse import urlsplit, urlunsplit

import cv2

logger = logging.getLogger(__name__)


def redact_uri(uri: str | None) -> str | None:
    if not uri:
        return uri
    try:
        parts = urlsplit(uri)
        if not parts.username and not parts.password:
            return uri
        host = parts.hostname or ""
        if parts.port:
            host = f"{host}:{parts.port}"
        return urlunsplit((parts.scheme, f"***:***@{host}", parts.path, parts.query, parts.fragment))
    except Exception:
        return "***"


async def probe_video_source(uri: str, timeout_seconds: float = 5.0) -> dict:
    """
    Open a video source briefly and read one frame.

    OpenCV's VideoCapture API is blocking, so this runs in a worker thread and
    is wrapped with an asyncio timeout to keep the API responsive.
    """
    started = time.monotonic()
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(_probe_video_source_sync, uri),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError:
        return {
            "ok": False,
            "message": f"Timed out after {timeout_seconds:.0f}s while testing source.",
            "latency_ms": round((time.monotonic() - started) * 1000.0, 2),
        }

    result["latency_ms"] = round((time.monotonic() - started) * 1000.0, 2)
    return result


def _probe_video_source_sync(uri: str) -> dict:
    cap = cv2.VideoCapture(uri)
    try:
        if not cap.isOpened():
            return {"ok": False, "message": "Could not open source."}

        ok, frame = cap.read()
        if not ok or frame is None:
            return {"ok": False, "message": "Source opened but no frame was readable."}

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or frame.shape[1])
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or frame.shape[0])
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        return {
            "ok": True,
            "message": "Source test succeeded.",
            "width": width,
            "height": height,
            "fps": round(fps, 2),
            "frame_count": frame_count if frame_count > 0 else None,
        }
    finally:
        cap.release()
