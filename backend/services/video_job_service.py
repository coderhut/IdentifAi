from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import cv2

from config import settings
from database.connection import AsyncSessionLocal
from database.models import ProcessingJob
from logger_service import enqueue_detection
from services.alert_service import alert_service
from services.evidence_service import save_event_evidence
from services.metrics_service import metrics_service

if TYPE_CHECKING:
    from engine.recognizer import FaceRecognizer

logger = logging.getLogger(__name__)


class VideoJobManager:
    def __init__(self) -> None:
        self.recognizer: FaceRecognizer | None = None
        self._tasks: dict[int, asyncio.Task] = {}
        self._cancel_events: dict[int, asyncio.Event] = {}

    def configure(self, recognizer: "FaceRecognizer") -> None:
        self.recognizer = recognizer

    def running_job_ids(self) -> list[int]:
        return [job_id for job_id, task in self._tasks.items() if not task.done()]

    async def start(self, job_id: int, inference_fps: float | None = None) -> None:
        if self.recognizer is None:
            raise RuntimeError("Recognizer is not initialized.")
        if job_id in self._tasks and not self._tasks[job_id].done():
            return
        if len(self.running_job_ids()) >= settings.max_video_job_workers:
            raise RuntimeError(
                f"Maximum video job workers reached ({settings.max_video_job_workers})."
            )

        cancel_event = asyncio.Event()
        self._cancel_events[job_id] = cancel_event
        self._tasks[job_id] = asyncio.create_task(
            self._run_job(job_id, inference_fps or settings.video_default_inference_fps, cancel_event)
        )

    async def cancel(self, job_id: int) -> None:
        event = self._cancel_events.get(job_id)
        if event:
            event.set()

        task = self._tasks.get(job_id)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        await self._set_job_status(job_id, "cancelled", progress=None)
        metrics_service.set_job_status(job_id, "cancelled")

    async def stop_all(self) -> None:
        for job_id in list(self._tasks.keys()):
            await self.cancel(job_id)

    async def _run_job(
        self,
        job_id: int,
        inference_fps: float,
        cancel_event: asyncio.Event,
    ) -> None:
        job = await self._get_job(job_id)
        if job is None:
            return
        if not job.input_path or not os.path.exists(job.input_path):
            await self._set_job_status(job_id, "error", error="Input video file not found.")
            return

        await self._set_job_status(job_id, "running", progress=0.0, started=True)
        metrics_service.set_job_status(job_id, "running")
        logger.info("Starting video job %d: %s", job_id, job.input_path)

        cap = await asyncio.to_thread(cv2.VideoCapture, job.input_path)
        try:
            if not cap.isOpened():
                raise RuntimeError("Could not open video file.")

            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            source_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frame_step = max(1, int(source_fps / max(inference_fps, 0.1))) if source_fps > 0 else 12
            await self._set_job_counts(job_id, frame_count=frame_count)

            frame_index = 0
            processed_frames = 0
            detections_count = 0
            while not cancel_event.is_set():
                ok, frame = await asyncio.to_thread(cap.read)
                if not ok or frame is None:
                    break

                should_process = frame_index % frame_step == 0
                if should_process:
                    detections_count += await self._process_frame(job_id, frame)
                    processed_frames += 1

                    progress = _progress(frame_index, frame_count)
                    await self._set_job_counts(
                        job_id,
                        progress=progress,
                        processed_frames=processed_frames,
                        detections_count=detections_count,
                    )

                frame_index += 1
                if frame_index % 120 == 0:
                    await asyncio.sleep(0)

            if cancel_event.is_set():
                await self._set_job_status(job_id, "cancelled", completed=True)
                metrics_service.set_job_status(job_id, "cancelled")
            else:
                await self._set_job_counts(
                    job_id,
                    progress=100.0,
                    processed_frames=processed_frames,
                    detections_count=detections_count,
                )
                await self._set_job_status(job_id, "completed", completed=True)
                metrics_service.set_job_status(job_id, "completed")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Video job %d failed: %s", job_id, exc)
            await self._set_job_status(job_id, "error", error=str(exc), completed=True)
            metrics_service.set_job_status(job_id, "error")
        finally:
            await asyncio.to_thread(cap.release)
            self._tasks.pop(job_id, None)
            self._cancel_events.pop(job_id, None)

    async def _process_frame(self, job_id: int, frame) -> int:
        if self.recognizer is None:
            return 0

        job = await self._get_job(job_id)
        if job is None:
            return 0

        started = time.monotonic()
        results = await self.recognizer.process_frame(frame)
        inference_ms = (time.monotonic() - started) * 1000.0
        camera_id = f"job:{job_id}"

        async with AsyncSessionLocal() as db:
            for result in results:
                await enqueue_detection(
                    person_id=result.person_id,
                    person_name=result.name,
                    confidence=result.confidence,
                    camera_id=camera_id,
                    source_id=job.source_id,
                    job_id=job_id,
                )
                if result.person_id is not None:
                    alert_service.check_and_fire(
                        person_id=result.person_id,
                        person_name=result.name,
                        confidence=result.confidence,
                        camera_id=camera_id,
                        source_id=job.source_id,
                        job_id=job_id,
                    )
                await save_event_evidence(
                    db=db,
                    frame=frame,
                    result=result,
                    camera_id=camera_id,
                    source_id=job.source_id,
                    job_id=job_id,
                )
            await db.commit()

        metrics_service.record_job_frame(
            job_id=job_id,
            inference_ms=inference_ms,
            detections=len(results),
        )
        return len(results)

    async def _get_job(self, job_id: int) -> ProcessingJob | None:
        async with AsyncSessionLocal() as db:
            return await db.get(ProcessingJob, job_id)

    async def _set_job_status(
        self,
        job_id: int,
        status: str,
        progress: float | None = None,
        error: str | None = None,
        started: bool = False,
        completed: bool = False,
    ) -> None:
        async with AsyncSessionLocal() as db:
            job = await db.get(ProcessingJob, job_id)
            if not job:
                return
            job.status = status
            if progress is not None:
                job.progress = progress
            if error is not None:
                job.error_message = error
            if started:
                job.started_at = datetime.now(timezone.utc)
            if completed:
                job.completed_at = datetime.now(timezone.utc)
            await db.commit()

    async def _set_job_counts(
        self,
        job_id: int,
        frame_count: int | None = None,
        progress: float | None = None,
        processed_frames: int | None = None,
        detections_count: int | None = None,
    ) -> None:
        async with AsyncSessionLocal() as db:
            job = await db.get(ProcessingJob, job_id)
            if not job:
                return
            if frame_count is not None:
                job.frame_count = frame_count
            if progress is not None:
                job.progress = progress
            if processed_frames is not None:
                job.processed_frames = processed_frames
            if detections_count is not None:
                job.detections_count = detections_count
            await db.commit()


def _progress(frame_index: int, frame_count: int) -> float:
    if frame_count <= 0:
        return 0.0
    return round(min(99.0, (frame_index / frame_count) * 100.0), 2)


video_job_manager = VideoJobManager()
