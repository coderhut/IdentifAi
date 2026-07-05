from __future__ import annotations

import os
import time

import cv2
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.models import EventEvidence


async def save_event_evidence(
    db: AsyncSession,
    frame: np.ndarray,
    result,
    camera_id: str,
    source_id: int | None = None,
    job_id: int | None = None,
) -> None:
    os.makedirs(settings.event_evidence_dir, exist_ok=True)

    timestamp = int(time.time() * 1000)
    base_name = f"event_{timestamp}_{source_id or 'local'}_{job_id or 'live'}"
    frame_path = os.path.join(settings.event_evidence_dir, f"{base_name}_frame.jpg")
    crop_path = os.path.join(settings.event_evidence_dir, f"{base_name}_face.jpg")

    cv2.imwrite(frame_path, frame)

    x1, y1, x2, y2 = [int(v) for v in result.bbox.tolist()]
    height, width = frame.shape[:2]
    margin = 24
    x1 = max(0, x1 - margin)
    y1 = max(0, y1 - margin)
    x2 = min(width, x2 + margin)
    y2 = min(height, y2 + margin)
    crop = frame[y1:y2, x1:x2]
    if crop.size > 0:
        cv2.imwrite(crop_path, crop)
    else:
        crop_path = None

    db.add(
        EventEvidence(
            source_id=source_id,
            job_id=job_id,
            person_id=result.person_id,
            person_name=result.name,
            confidence=result.confidence,
            camera_id=camera_id,
            face_crop_path=crop_path,
            frame_path=frame_path,
        )
    )
