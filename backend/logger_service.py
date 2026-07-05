"""
logger_service.py
-----------------
Background task that persists detection events to PostgreSQL.

Rather than writing to the DB on every frame (which could be 25x/sec),
we debounce: a person is only logged once per LOG_DEBOUNCE_SECONDS window
to avoid flooding the detection_logs table.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict

from database.connection import AsyncSessionLocal
from database.models import DetectionLog

logger = logging.getLogger(__name__)

# Seconds between logs for the same person on the same camera
LOG_DEBOUNCE_SECONDS = 10.0

# (person_id, camera_id) → last_logged_timestamp
_last_logged: dict[tuple, float] = defaultdict(float)

_queue: asyncio.Queue = asyncio.Queue(maxsize=500)


async def enqueue_detection(
    person_id: int | None,
    person_name: str | None,
    confidence: float,
    camera_id: str = "cam0",
    source_id: int | None = None,
    job_id: int | None = None,
) -> None:
    """
    Called from the recognition pipeline for every matched face.
    Debounced to avoid per-frame DB writes.
    """
    key = (person_id, camera_id, source_id, job_id)
    now = time.monotonic()
    if now - _last_logged[key] < LOG_DEBOUNCE_SECONDS:
        return
    _last_logged[key] = now

    try:
        _queue.put_nowait(
            {
                "person_id": person_id,
                "person_name": person_name,
                "confidence": confidence,
                "camera_id": camera_id,
                "source_id": source_id,
                "job_id": job_id,
            }
        )
    except asyncio.QueueFull:
        logger.warning("Detection log queue full — dropping event.")


async def detection_logger_loop() -> None:
    """
    Background coroutine: drains the queue and bulk-inserts into PostgreSQL.
    Run as an asyncio Task from main.py lifespan.
    """
    logger.info("Detection logger loop started.")
    while True:
        try:
            item = await asyncio.wait_for(_queue.get(), timeout=2.0)
        except asyncio.TimeoutError:
            continue
        except asyncio.CancelledError:
            break

        try:
            async with AsyncSessionLocal() as db:
                log = DetectionLog(
                    person_id=item["person_id"],
                    person_name=item["person_name"],
                    confidence=item["confidence"],
                    camera_id=item["camera_id"],
                    source_id=item["source_id"],
                    job_id=item["job_id"],
                )
                db.add(log)
                await db.commit()
        except Exception as exc:
            logger.error("Failed to write detection log: %s", exc)
