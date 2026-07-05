from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.models import EventEvidence, ProcessingJob


@dataclass
class CleanupResult:
    files_deleted: int = 0
    bytes_deleted: int = 0
    evidence_rows_deleted: int = 0
    job_rows_deleted: int = 0


async def storage_summary(db: AsyncSession) -> dict:
    evidence_count = len((await db.execute(select(EventEvidence.id))).scalars().all())
    job_count = len((await db.execute(select(ProcessingJob.id))).scalars().all())
    directories = [
        settings.event_evidence_dir,
        settings.video_upload_dir,
        settings.rtsp_snapshot_dir,
        "data/unknowns",
        settings.tensorrt_cache_path,
    ]
    return {
        "retention_days": settings.event_retention_days,
        "max_evidence_storage_gb": settings.max_evidence_storage_gb,
        "evidence_rows": evidence_count,
        "job_rows": job_count,
        "directories": [_directory_summary(path) for path in directories],
    }


async def cleanup_old_data(
    db: AsyncSession,
    retention_days: int | None = None,
    include_video_uploads: bool = True,
) -> CleanupResult:
    days = retention_days or settings.event_retention_days
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = CleanupResult()

    await _cleanup_evidence_rows(db, cutoff, result)
    await _cleanup_completed_jobs(db, cutoff, result, include_video_uploads)

    for path in ("data/unknowns", settings.rtsp_snapshot_dir):
        _delete_old_files(path, cutoff, result)

    await db.commit()
    return result


async def _cleanup_evidence_rows(
    db: AsyncSession,
    cutoff: datetime,
    result: CleanupResult,
) -> None:
    rows = (
        await db.execute(select(EventEvidence).where(EventEvidence.created_at < cutoff))
    ).scalars().all()

    for row in rows:
        for path in (row.face_crop_path, row.frame_path):
            _delete_file(path, result)
        await db.delete(row)
        result.evidence_rows_deleted += 1


async def _cleanup_completed_jobs(
    db: AsyncSession,
    cutoff: datetime,
    result: CleanupResult,
    include_video_uploads: bool,
) -> None:
    rows = (
        await db.execute(
            select(ProcessingJob).where(
                ProcessingJob.status.in_(("completed", "cancelled", "error")),
                or_(ProcessingJob.completed_at < cutoff, ProcessingJob.created_at < cutoff),
            )
        )
    ).scalars().all()

    upload_root = Path(settings.video_upload_dir).resolve()
    for row in rows:
        if include_video_uploads and row.input_path and _is_under(row.input_path, upload_root):
            _delete_file(row.input_path, result)
        await db.delete(row)
        result.job_rows_deleted += 1


def _directory_summary(path: str) -> dict:
    root = Path(path)
    if not root.exists():
        return {"path": path, "exists": False, "files": 0, "bytes": 0}

    files = 0
    total_bytes = 0
    for current_root, _, filenames in os.walk(root):
        for filename in filenames:
            file_path = Path(current_root) / filename
            try:
                total_bytes += file_path.stat().st_size
                files += 1
            except OSError:
                continue
    return {"path": path, "exists": True, "files": files, "bytes": total_bytes}


def _delete_old_files(path: str, cutoff: datetime, result: CleanupResult) -> None:
    root = Path(path)
    if not root.exists():
        return
    cutoff_ts = cutoff.timestamp()
    for current_root, _, filenames in os.walk(root):
        for filename in filenames:
            file_path = Path(current_root) / filename
            try:
                if file_path.stat().st_mtime < cutoff_ts:
                    _delete_file(str(file_path), result)
            except OSError:
                continue


def _delete_file(path: str | None, result: CleanupResult) -> None:
    if not path:
        return
    try:
        file_path = Path(path)
        if not file_path.is_file():
            return
        size = file_path.stat().st_size
        file_path.unlink()
        result.files_deleted += 1
        result.bytes_deleted += size
    except OSError:
        return


def _is_under(path: str, root: Path) -> bool:
    try:
        Path(path).resolve().relative_to(root)
        return True
    except ValueError:
        return False
