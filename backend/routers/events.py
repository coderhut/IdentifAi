from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_db
from database.models import EventEvidence

router = APIRouter(prefix="/events", tags=["events"])


class EventOut(BaseModel):
    id: int
    source_id: int | None
    job_id: int | None
    person_id: int | None
    person_name: str | None
    confidence: float | None
    camera_id: str | None
    has_face_crop: bool
    has_frame: bool
    created_at: datetime


@router.get("", response_model=list[EventOut])
async def list_events(
    source_id: int | None = None,
    job_id: int | None = None,
    known: bool | None = None,
    limit: int = 200,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(EventEvidence).order_by(EventEvidence.created_at.desc()).limit(limit)
    if source_id is not None:
        stmt = stmt.where(EventEvidence.source_id == source_id)
    if job_id is not None:
        stmt = stmt.where(EventEvidence.job_id == job_id)
    if known is True:
        stmt = stmt.where(EventEvidence.person_id.isnot(None))
    elif known is False:
        stmt = stmt.where(EventEvidence.person_id.is_(None))

    result = await db.execute(stmt)
    return [_event_out(event) for event in result.scalars().all()]


@router.get("/{event_id}/image/{kind}")
async def get_event_image(event_id: int, kind: str, db: AsyncSession = Depends(get_db)):
    if kind not in {"face", "frame"}:
        raise HTTPException(status_code=400, detail="Image kind must be face or frame")
    event = await db.get(EventEvidence, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    path = event.face_crop_path if kind == "face" else event.frame_path
    if not path:
        raise HTTPException(status_code=404, detail="Image not available")
    return FileResponse(path, media_type="image/jpeg")


def _event_out(event: EventEvidence) -> EventOut:
    return EventOut(
        id=event.id,
        source_id=event.source_id,
        job_id=event.job_id,
        person_id=event.person_id,
        person_name=event.person_name,
        confidence=event.confidence,
        camera_id=event.camera_id,
        has_face_crop=bool(event.face_crop_path),
        has_frame=bool(event.frame_path),
        created_at=event.created_at,
    )
