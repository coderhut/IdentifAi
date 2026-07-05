from __future__ import annotations

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from database.models import AlertLog, DetectionLog

router = APIRouter(prefix="/exports", tags=["exports"])


@router.get("/detections.csv")
async def export_detections_csv(
    person_id: int | None = None,
    source_id: int | None = None,
    job_id: int | None = None,
    known: bool | None = None,
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    limit: int = Query(default=5000, ge=1, le=50000),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(DetectionLog).order_by(DetectionLog.detected_at.desc()).limit(limit)
    if person_id is not None:
        stmt = stmt.where(DetectionLog.person_id == person_id)
    if source_id is not None:
        stmt = stmt.where(DetectionLog.source_id == source_id)
    if job_id is not None:
        stmt = stmt.where(DetectionLog.job_id == job_id)
    if known is True:
        stmt = stmt.where(DetectionLog.person_id.isnot(None))
    elif known is False:
        stmt = stmt.where(DetectionLog.person_id.is_(None))
    if min_confidence is not None:
        stmt = stmt.where(DetectionLog.confidence >= min_confidence)
    if start_at is not None:
        stmt = stmt.where(DetectionLog.detected_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(DetectionLog.detected_at <= end_at)

    result = await db.execute(stmt)
    rows = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "person_id",
            "person_name",
            "confidence",
            "camera_id",
            "source_id",
            "job_id",
            "detected_at",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.person_id,
                row.person_name,
                row.confidence,
                row.camera_id,
                row.source_id,
                row.job_id,
                row.detected_at.isoformat() if row.detected_at else "",
            ]
        )

    return _csv_response(output, "detections.csv")


@router.get("/alerts.csv")
async def export_alerts_csv(
    person_id: int | None = None,
    source_id: int | None = None,
    job_id: int | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    limit: int = Query(default=5000, ge=1, le=50000),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(AlertLog).order_by(AlertLog.fired_at.desc()).limit(limit)
    if person_id is not None:
        stmt = stmt.where(AlertLog.person_id == person_id)
    if source_id is not None:
        stmt = stmt.where(AlertLog.source_id == source_id)
    if job_id is not None:
        stmt = stmt.where(AlertLog.job_id == job_id)
    if start_at is not None:
        stmt = stmt.where(AlertLog.fired_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(AlertLog.fired_at <= end_at)

    result = await db.execute(stmt)
    rows = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "rule_id",
            "person_id",
            "person_name",
            "confidence",
            "camera_id",
            "source_id",
            "job_id",
            "fired_at",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.rule_id,
                row.person_id,
                row.person_name,
                row.confidence,
                row.camera_id,
                row.source_id,
                row.job_id,
                row.fired_at.isoformat() if row.fired_at else "",
            ]
        )

    return _csv_response(output, "alerts.csv")


def _csv_response(output: io.StringIO, filename: str) -> StreamingResponse:
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
