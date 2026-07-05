"""
logs.py
-------
Detection log endpoints.

GET /logs              → paginated list of detection events
GET /logs/summary      → count of detections per person (last N hours)
DELETE /logs           → clear all logs (admin)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from database.models import DetectionLog

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/logs", tags=["logs"])


# --- Schemas ---

class LogEntry(BaseModel):
    id: int
    person_id: Optional[int]
    person_name: Optional[str]
    confidence: Optional[float]
    camera_id: Optional[str]
    source_id: Optional[int] = None
    job_id: Optional[int] = None
    detected_at: datetime

    model_config = {"from_attributes": True}


class PersonSummary(BaseModel):
    person_name: str
    count: int


# --- Endpoints ---

@router.get("/", response_model=list[LogEntry], summary="Get detection log")
async def get_logs(
    person_id: Optional[int] = Query(None, description="Filter by person ID"),
    source_id: Optional[int] = Query(None, description="Filter by video source ID"),
    job_id: Optional[int] = Query(None, description="Filter by processing job ID"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Return paginated detection log entries, newest first."""
    stmt = select(DetectionLog).order_by(DetectionLog.detected_at.desc())
    if person_id is not None:
        stmt = stmt.where(DetectionLog.person_id == person_id)
    if source_id is not None:
        stmt = stmt.where(DetectionLog.source_id == source_id)
    if job_id is not None:
        stmt = stmt.where(DetectionLog.job_id == job_id)
    stmt = stmt.limit(limit).offset(offset)
    result = await db.execute(stmt)
    logs = result.scalars().all()
    return [LogEntry.model_validate(log) for log in logs]


@router.get("/summary", response_model=list[PersonSummary], summary="Detection count per person")
async def get_summary(
    hours: int = Query(24, ge=1, le=720, description="Look-back window in hours"),
    db: AsyncSession = Depends(get_db),
):
    """Return detection counts grouped by person name for the last N hours."""
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    stmt = (
        select(
            DetectionLog.person_name,
            func.count(DetectionLog.id).label("count"),
        )
        .where(DetectionLog.detected_at >= cutoff)
        .where(DetectionLog.person_name.isnot(None))
        .group_by(DetectionLog.person_name)
        .order_by(func.count(DetectionLog.id).desc())
    )
    result = await db.execute(stmt)
    rows = result.all()
    return [PersonSummary(person_name=row.person_name, count=row.count) for row in rows]


@router.delete("/", status_code=204, summary="Clear all detection logs")
async def clear_logs(db: AsyncSession = Depends(get_db)):
    """Delete all detection log entries (admin / development use)."""
    await db.execute(delete(DetectionLog))
    await db.commit()
    logger.warning("All detection logs cleared.")
