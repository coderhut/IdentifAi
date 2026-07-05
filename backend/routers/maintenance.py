from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.connection import get_db
from services.maintenance_service import cleanup_old_data, storage_summary

router = APIRouter(prefix="/maintenance", tags=["maintenance"])


class DirectorySummary(BaseModel):
    path: str
    exists: bool
    files: int
    bytes: int


class StorageSummary(BaseModel):
    retention_days: int
    max_evidence_storage_gb: float
    evidence_rows: int
    job_rows: int
    directories: list[DirectorySummary]


class CleanupResponse(BaseModel):
    retention_days: int
    files_deleted: int
    bytes_deleted: int
    evidence_rows_deleted: int
    job_rows_deleted: int


@router.get("/storage", response_model=StorageSummary)
async def get_storage_summary(db: AsyncSession = Depends(get_db)):
    return StorageSummary(**await storage_summary(db))


@router.post("/cleanup", response_model=CleanupResponse)
async def run_cleanup(
    retention_days: int = Query(default=settings.event_retention_days, ge=1, le=3650),
    include_video_uploads: bool = True,
    db: AsyncSession = Depends(get_db),
):
    result = await cleanup_old_data(
        db=db,
        retention_days=retention_days,
        include_video_uploads=include_video_uploads,
    )
    return CleanupResponse(
        retention_days=retention_days,
        files_deleted=result.files_deleted,
        bytes_deleted=result.bytes_deleted,
        evidence_rows_deleted=result.evidence_rows_deleted,
        job_rows_deleted=result.job_rows_deleted,
    )
