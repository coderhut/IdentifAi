from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

import cv2
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.connection import get_db
from database.models import DetectionLog, VideoSource
from services.rtsp_worker import source_worker_manager
from services.source_service import probe_video_source, redact_uri

router = APIRouter(prefix="/sources", tags=["sources"])


class SourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_type: str = Field(default="rtsp", pattern="^(rtsp|local_webcam|video_file)$")
    uri: str | None = None
    enabled: bool = True
    inference_fps: float | None = Field(default=None, ge=0.1, le=30)
    config_json: dict[str, Any] = Field(default_factory=dict)


class SourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    uri: str | None = None
    enabled: bool | None = None
    inference_fps: float | None = Field(default=None, ge=0.1, le=30)
    config_json: dict[str, Any] | None = None


class SourceOut(BaseModel):
    id: int
    name: str
    source_type: str
    uri: str | None
    redacted_uri: str | None
    enabled: bool
    status: str
    inference_fps: float
    config_json: dict[str, Any]
    last_error: str | None
    has_snapshot: bool
    recent_detections: int
    created_at: datetime
    updated_at: datetime


class SourceTestRequest(BaseModel):
    uri: str


class SourceTestResponse(BaseModel):
    ok: bool
    message: str
    latency_ms: float
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    frame_count: int | None = None


@router.get("", response_model=list[SourceOut])
async def list_sources(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(VideoSource).order_by(VideoSource.created_at.desc()))
    sources = result.scalars().all()
    return [await _source_out(db, source) for source in sources]


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
async def create_source(payload: SourceCreate, db: AsyncSession = Depends(get_db)):
    source = VideoSource(
        name=payload.name.strip(),
        source_type=payload.source_type,
        uri=payload.uri.strip() if payload.uri else None,
        enabled=payload.enabled,
        inference_fps=payload.inference_fps or settings.rtsp_default_inference_fps,
        config_json=payload.config_json,
    )
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return await _source_out(db, source)


@router.post("/test", response_model=SourceTestResponse)
async def test_source(payload: SourceTestRequest):
    return SourceTestResponse(
        **await probe_video_source(
            payload.uri,
            timeout_seconds=settings.rtsp_probe_timeout_seconds,
        )
    )


@router.get("/{source_id}", response_model=SourceOut)
async def get_source(source_id: int, db: AsyncSession = Depends(get_db)):
    source = await db.get(VideoSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return await _source_out(db, source)


@router.patch("/{source_id}", response_model=SourceOut)
async def update_source(
    source_id: int,
    payload: SourceUpdate,
    db: AsyncSession = Depends(get_db),
):
    source = await db.get(VideoSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    if payload.name is not None:
        source.name = payload.name.strip()
    if payload.uri is not None:
        source.uri = payload.uri.strip()
    if payload.enabled is not None:
        source.enabled = payload.enabled
    if payload.inference_fps is not None:
        source.inference_fps = payload.inference_fps
    if payload.config_json is not None:
        source.config_json = payload.config_json

    await db.commit()
    await db.refresh(source)
    return await _source_out(db, source)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(source_id: int, db: AsyncSession = Depends(get_db)):
    await source_worker_manager.stop(source_id)
    source = await db.get(VideoSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    await db.delete(source)
    await db.commit()


@router.post("/{source_id}/start")
async def start_source(source_id: int, db: AsyncSession = Depends(get_db)):
    source = await db.get(VideoSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    if not source.enabled:
        raise HTTPException(status_code=400, detail="Source is disabled")
    if source.source_type != "rtsp":
        raise HTTPException(status_code=400, detail="Only RTSP sources can be started")

    try:
        await source_worker_manager.start(source_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "starting", "source_id": source_id}


@router.post("/{source_id}/stop")
async def stop_source(source_id: int):
    await source_worker_manager.stop(source_id)
    return {"status": "stopped", "source_id": source_id}


@router.get("/{source_id}/snapshot")
async def get_source_snapshot(source_id: int, db: AsyncSession = Depends(get_db)):
    source = await db.get(VideoSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    if not source.latest_snapshot_path:
        raise HTTPException(status_code=404, detail="No snapshot available")
    return FileResponse(source.latest_snapshot_path, media_type="image/jpeg")


@router.get("/{source_id}/mjpeg")
async def get_source_mjpeg(source_id: int, db: AsyncSession = Depends(get_db)):
    source = await db.get(VideoSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.source_type != "rtsp":
        raise HTTPException(status_code=400, detail="Only RTSP sources support MJPEG preview")
    if not source.uri:
        raise HTTPException(status_code=400, detail="Source URI is empty")

    try:
        cap = await asyncio.wait_for(
            asyncio.to_thread(cv2.VideoCapture, source.uri),
            timeout=settings.rtsp_probe_timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail=f"Timed out after {settings.rtsp_probe_timeout_seconds:.0f}s opening RTSP preview",
        ) from exc

    if not cap.isOpened():
        await asyncio.to_thread(cap.release)
        raise HTTPException(status_code=400, detail="Could not open RTSP preview")

    return StreamingResponse(
        _mjpeg_preview_frames(cap),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


async def _source_out(db: AsyncSession, source: VideoSource) -> SourceOut:
    count_result = await db.execute(
        select(DetectionLog.id)
        .where(DetectionLog.source_id == source.id)
        .order_by(DetectionLog.detected_at.desc())
        .limit(25)
    )
    return SourceOut(
        id=source.id,
        name=source.name,
        source_type=source.source_type,
        uri=source.uri,
        redacted_uri=redact_uri(source.uri),
        enabled=source.enabled,
        status=source.status,
        inference_fps=source.inference_fps,
        config_json=source.config_json or {},
        last_error=source.last_error,
        has_snapshot=bool(source.latest_snapshot_path),
        recent_detections=len(count_result.scalars().all()),
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


async def _mjpeg_preview_frames(cap: cv2.VideoCapture):
    try:
        frame_interval = 1.0 / 8.0
        while True:
            ok, frame = await asyncio.to_thread(cap.read)
            if not ok or frame is None:
                await asyncio.sleep(0.2)
                continue

            ok, encoded = await asyncio.to_thread(
                cv2.imencode,
                ".jpg",
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), 70],
            )
            if not ok:
                await asyncio.sleep(0.05)
                continue

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                b"Cache-Control: no-cache\r\n\r\n"
                + encoded.tobytes()
                + b"\r\n"
            )
            await asyncio.sleep(frame_interval)
    finally:
        await asyncio.to_thread(cap.release)
