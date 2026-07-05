"""
cameras.py
----------
Lists available camera devices.

We avoid probing cameras with cv2.VideoCapture while the stream is active
because Windows DirectShow does not allow two concurrent opens of the same
device, which would break the live feed.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cameras", tags=["cameras"])


class CameraDevice(BaseModel):
    index: int
    name: str


@router.get("/", response_model=list[CameraDevice], summary="List available cameras")
async def list_cameras():
    """
    Return the currently active camera.  Avoids probing all indices with
    cv2.VideoCapture while the stream is running, which would break the live feed
    on Windows (DirectShow only allows one consumer per device at a time).
    """
    from routers.stream import camera_stream

    devices: list[CameraDevice] = []

    if camera_stream is not None:
        idx = camera_stream._camera_index
        devices.append(CameraDevice(index=idx, name=f"Camera {idx} (Active)"))

    # Always include Camera 0 as a fallback even when the stream hasn't started
    if not devices:
        devices.append(CameraDevice(index=0, name="Camera 0"))

    logger.info("Returning %d camera(s).", len(devices))
    return devices
