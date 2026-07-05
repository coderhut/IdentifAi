from __future__ import annotations

import os
import time
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.connection import get_db
from database.models import EventEvidence, ProcessingJob
from services.video_job_service import video_job_manager

router = APIRouter(prefix="/video-jobs", tags=["video-jobs"])


class VideoJobCreate(BaseModel):
    input_path: str = Field(min_length=1)
    source_id: int | None = None
    inference_fps: float | None = Field(default=None, ge=0.1, le=30)
    auto_start: bool = True


class VideoJobOut(BaseModel):
    id: int
    source_id: int | None
    job_type: str
    input_path: str | None
    status: str
    progress: float
    frame_count: int | None
    processed_frames: int
    detections_count: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class EventOut(BaseModel):
    id: int
    source_id: int | None
    job_id: int | None
    person_id: int | None
    person_name: str | None
    confidence: float | None
    camera_id: str | None
    face_crop_path: str | None
    frame_path: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


@router.get("", response_model=list[VideoJobOut])
async def list_jobs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProcessingJob).order_by(ProcessingJob.created_at.desc()))
    return [VideoJobOut.model_validate(job) for job in result.scalars().all()]


@router.post("", response_model=VideoJobOut, status_code=status.HTTP_201_CREATED)
async def create_job(payload: VideoJobCreate, db: AsyncSession = Depends(get_db)):
    if not os.path.exists(payload.input_path):
        raise HTTPException(status_code=400, detail="Input file path does not exist")

    job = ProcessingJob(
        source_id=payload.source_id,
        job_type="video_file",
        input_path=payload.input_path,
        status="queued",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    if payload.auto_start:
        try:
            await video_job_manager.start(job.id, payload.inference_fps)
        except RuntimeError as exc:
            job.status = "error"
            job.error_message = str(exc)
            await db.commit()
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return VideoJobOut.model_validate(job)


@router.post("/upload", response_model=VideoJobOut, status_code=status.HTTP_201_CREATED)
async def upload_job(
    video: UploadFile = File(...),
    inference_fps: float = Form(default=settings.video_default_inference_fps),
    auto_start: bool = Form(default=True),
    db: AsyncSession = Depends(get_db),
):
    os.makedirs(settings.video_upload_dir, exist_ok=True)
    safe_name = os.path.basename(video.filename or f"video_{int(time.time())}.mp4")
    target_path = os.path.join(settings.video_upload_dir, f"{int(time.time() * 1000)}_{safe_name}")

    with open(target_path, "wb") as fh:
        while chunk := await video.read(1024 * 1024):
            fh.write(chunk)

    job = ProcessingJob(
        job_type="video_file",
        input_path=target_path,
        status="queued",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    if auto_start:
        try:
            await video_job_manager.start(job.id, inference_fps)
        except RuntimeError as exc:
            job.status = "error"
            job.error_message = str(exc)
            await db.commit()
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return VideoJobOut.model_validate(job)


@router.get("/{job_id}", response_model=VideoJobOut)
async def get_job(job_id: int, db: AsyncSession = Depends(get_db)):
    job = await db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return VideoJobOut.model_validate(job)


@router.post("/{job_id}/cancel")
async def cancel_job(job_id: int, db: AsyncSession = Depends(get_db)):
    job = await db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    await video_job_manager.cancel(job_id)
    return {"status": "cancelled", "job_id": job_id}


@router.get("/{job_id}/events", response_model=list[EventOut])
async def get_job_events(
    job_id: int,
    limit: int = 200,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(EventEvidence)
        .where(EventEvidence.job_id == job_id)
        .order_by(EventEvidence.created_at.desc())
        .limit(limit)
    )
    return [EventOut.model_validate(event) for event in result.scalars().all()]
