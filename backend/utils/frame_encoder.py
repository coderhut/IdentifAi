"""
frame_encoder.py
----------------
Utilities for converting OpenCV BGR frames to bytes suitable for WebSocket
streaming (MJPEG-over-WebSocket).
"""

from __future__ import annotations

import cv2
import numpy as np

from config import settings


def encode_frame(frame: np.ndarray, quality: int | None = None) -> bytes:
    """
    Encode a BGR frame as JPEG bytes.

    Parameters
    ----------
    frame : np.ndarray
        BGR image (H x W x 3).
    quality : int, optional
        JPEG quality 1–100.  Defaults to settings.stream_jpeg_quality.

    Returns
    -------
    bytes
        Raw JPEG bytes ready to send over WebSocket.
    """
    q = quality if quality is not None else settings.stream_jpeg_quality
    encode_params = [cv2.IMWRITE_JPEG_QUALITY, q]
    success, buffer = cv2.imencode(".jpg", frame, encode_params)
    if not success:
        raise RuntimeError("Failed to JPEG-encode frame.")
    return buffer.tobytes()


def frame_to_base64(frame: np.ndarray, quality: int | None = None) -> str:
    """
    Encode a BGR frame as a base64 JPEG data-URL string.
    Useful for embedding directly in JSON WebSocket messages.
    """
    import base64
    raw = encode_frame(frame, quality)
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"
