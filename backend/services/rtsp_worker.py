from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import TYPE_CHECKING

import cv2
from sqlalchemy import select

from config import settings
from database.connection import AsyncSessionLocal
from database.models import VideoSource
from logger_service import enqueue_detection
from services.alert_service import alert_service
from services.evidence_service import save_event_evidence
from services.metrics_service import metrics_service
from services.source_service import redact_uri

if TYPE_CHECKING:
    from engine.recognizer import FaceRecognizer

logger = logging.getLogger(__name__)


class SourceWorkerManager:
    def __init__(self) -> None:
        self.recognizer: FaceRecognizer | None = None
        self._tasks: dict[int, asyncio.Task] = {}
        self._stop_events: dict[int, asyncio.Event] = {}

    def configure(self, recognizer: "FaceRecognizer") -> None:
        self.recognizer = recognizer

    def running_source_ids(self) -> list[int]:
        return [
            source_id
            for source_id, task in self._tasks.items()
            if not task.done()
        ]

    async def start(self, source_id: int) -> None:
        if self.recognizer is None:
            raise RuntimeError("Recognizer is not initialized.")
        if source_id in self._tasks and not self._tasks[source_id].done():
            return
        if len(self.running_source_ids()) >= settings.max_live_source_workers:
            raise RuntimeError(
                f"Maximum live source workers reached ({settings.max_live_source_workers})."
            )

        stop_event = asyncio.Event()
        self._stop_events[source_id] = stop_event
        self._tasks[source_id] = asyncio.create_task(
            self._run_source(source_id, stop_event)
        )

    async def stop(self, source_id: int) -> None:
        event = self._stop_events.get(source_id)
        if event:
            event.set()

        task = self._tasks.get(source_id)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        self._tasks.pop(source_id, None)
        self._stop_events.pop(source_id, None)
        await self._set_source_status(source_id, "stopped")
        metrics_service.set_source_status(source_id, "stopped")

    async def stop_all(self) -> None:
        for source_id in list(self._tasks.keys()):
            await self.stop(source_id)

    async def _run_source(self, source_id: int, stop_event: asyncio.Event) -> None:
        source = await self._get_source(source_id)
        if source is None:
            return
        if source.source_type != "rtsp":
            await self._set_source_status(source_id, "error", "Only RTSP sources can be started.")
            return
        if not source.uri:
            await self._set_source_status(source_id, "error", "Source URI is empty.")
            return

        await self._set_source_status(source_id, "connecting")
        metrics_service.set_source_status(source_id, "connecting")
        safe_uri = redact_uri(source.uri)
        logger.info("Starting RTSP source %d (%s)", source_id, safe_uri)

        try:
            await self._capture_loop(source_id, source.uri, source.inference_fps, stop_event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("RTSP source %d failed: %s", source_id, exc)
            await self._set_source_status(source_id, "error", str(exc))
            metrics_service.set_source_status(source_id, "error")
        finally:
            if stop_event.is_set():
                await self._set_source_status(source_id, "stopped")
                metrics_service.set_source_status(source_id, "stopped")

    async def _capture_loop(
        self,
        source_id: int,
        uri: str,
        inference_fps: float,
        stop_event: asyncio.Event,
    ) -> None:
        try:
            cap = await asyncio.wait_for(
                asyncio.to_thread(cv2.VideoCapture, uri),
                timeout=settings.rtsp_probe_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise RuntimeError(
                f"Timed out after {settings.rtsp_probe_timeout_seconds:.0f}s opening RTSP source."
            ) from exc

        try:
            if not cap.isOpened():
                raise RuntimeError("Could not open RTSP source.")

            await self._set_source_status(source_id, "running")
            metrics_service.set_source_status(source_id, "running")
            os.makedirs(settings.rtsp_snapshot_dir, exist_ok=True)

            inference_interval = 1.0 / max(inference_fps or settings.rtsp_default_inference_fps, 0.1)
            snapshot_interval = 1.0 / max(settings.rtsp_snapshot_fps, 0.1)
            next_inference = 0.0
            next_snapshot = 0.0

            while not stop_event.is_set():
                decode_started = time.monotonic()
                ok, frame = await asyncio.to_thread(cap.read)
                decode_ms = (time.monotonic() - decode_started) * 1000.0
                if not ok or frame is None:
                    await asyncio.sleep(0.25)
                    continue

                now = time.monotonic()
                if now >= next_snapshot:
                    await self._save_snapshot(source_id, frame)
                    next_snapshot = now + snapshot_interval

                if now < next_inference:
                    await asyncio.sleep(0.005)
                    continue

                next_inference = now + inference_interval
                await self._process_frame(source_id, frame, decode_ms)
        finally:
            await asyncio.to_thread(cap.release)

    async def _process_frame(self, source_id: int, frame, decode_ms: float) -> None:
        if self.recognizer is None:
            return

        started = time.monotonic()
        results = await self.recognizer.process_frame(frame)
        inference_ms = (time.monotonic() - started) * 1000.0
        camera_id = f"source:{source_id}"

        async with AsyncSessionLocal() as db:
            for result in results:
                await enqueue_detection(
                    person_id=result.person_id,
                    person_name=result.name,
                    confidence=result.confidence,
                    camera_id=camera_id,
                    source_id=source_id,
                )
                if result.person_id is not None:
                    alert_service.check_and_fire(
                        person_id=result.person_id,
                        person_name=result.name,
                        confidence=result.confidence,
                        camera_id=camera_id,
                        source_id=source_id,
                    )
                await save_event_evidence(
                    db=db,
                    frame=frame,
                    result=result,
                    camera_id=camera_id,
                    source_id=source_id,
                )
            await db.commit()

        metrics_service.record_source_frame(
            source_id=source_id,
            inference_ms=inference_ms,
            decode_ms=decode_ms,
            detections=len(results),
        )

    async def _save_snapshot(self, source_id: int, frame) -> None:
        path = os.path.join(settings.rtsp_snapshot_dir, f"source_{source_id}.jpg")
        ok = await asyncio.to_thread(cv2.imwrite, path, frame)
        if not ok:
            return

        async with AsyncSessionLocal() as db:
            source = await db.get(VideoSource, source_id)
            if source:
                source.latest_snapshot_path = path
                await db.commit()

    async def _get_source(self, source_id: int) -> VideoSource | None:
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(VideoSource).where(VideoSource.id == source_id))
            return result.scalar_one_or_none()

    async def _set_source_status(
        self,
        source_id: int,
        status: str,
        error: str | None = None,
    ) -> None:
        async with AsyncSessionLocal() as db:
            source = await db.get(VideoSource, source_id)
            if source:
                source.status = status
                source.last_error = error
                await db.commit()


source_worker_manager = SourceWorkerManager()
