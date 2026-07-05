"""
stream.py
---------
WebSocket endpoint that streams annotated video frames from the active camera.

Protocol
--------
Client connects to ws://127.0.0.1:8000/ws/stream

Server sends JSON messages:
  {
    "type": "frame",
    "data": "<base64 JPEG data-URL>",
    "faces": [
      {
        "name": "Alice",
        "person_id": 3,
        "confidence": 0.87,
        "bbox": [x1, y1, x2, y2]
      },
      ...
    ],
    "fps": 24.1
  }

Client can send:
  { "type": "set_camera", "index": 1 }
  { "type": "capture_frame" }   → server replies with a "frame" message tagged
                                  with "capture": true for enrollment use.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import os
import numpy as np
from typing import TYPE_CHECKING

import cv2
from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from config import settings
from utils.drawing import draw_faces
from utils.frame_encoder import frame_to_base64

from logger_service import enqueue_detection

if TYPE_CHECKING:
    from engine.recognizer import FaceRecognizer

logger = logging.getLogger(__name__)
router = APIRouter()
UNKNOWNS_DIR = "data/unknowns"
UNKNOWN_CACHE_TTL_SECONDS = 3600.0
UNKNOWN_FILE_TTL_SECONDS = 86400.0
UNKNOWN_SIMILARITY_THRESHOLD = 0.6
_recent_unknowns: list[tuple[float, np.ndarray]] = []


class RecognizedFacePayload(BaseModel):
    name: str
    person_id: int | None
    confidence: float
    bbox: list[int]


class RecognizeFrameResponse(BaseModel):
    faces: list[RecognizedFacePayload]
    width: int
    height: int
    inference_ms: float


recognizer: "FaceRecognizer | None" = None


def _decode_uploaded_frame(contents: bytes) -> np.ndarray:
    arr = np.frombuffer(contents, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Could not decode uploaded frame.")
    return frame


def _cleanup_unknown_files(now: float) -> None:
    if not os.path.exists(UNKNOWNS_DIR):
        return

    for filename in os.listdir(UNKNOWNS_DIR):
        path = os.path.join(UNKNOWNS_DIR, filename)
        if not os.path.isfile(path):
            continue
        try:
            if now - os.path.getmtime(path) > UNKNOWN_FILE_TTL_SECONDS:
                os.remove(path)
        except OSError as exc:
            logger.warning("Failed to cleanup unknown file %s: %s", path, exc)


def _save_unknown_face(result) -> None:
    now = time.time()
    global _recent_unknowns
    _recent_unknowns = [
        (timestamp, emb)
        for timestamp, emb in _recent_unknowns
        if now - timestamp < UNKNOWN_CACHE_TTL_SECONDS
    ]

    for _, cached_emb in _recent_unknowns:
        sim = float(np.dot(result.embedding, cached_emb))
        if sim > UNKNOWN_SIMILARITY_THRESHOLD:
            return

    os.makedirs(UNKNOWNS_DIR, exist_ok=True)
    _cleanup_unknown_files(now)

    filename = f"unknown_{int(now * 1000)}"
    jpg_path = os.path.join(UNKNOWNS_DIR, f"{filename}.jpg")
    npy_path = os.path.join(UNKNOWNS_DIR, f"{filename}.npy")

    cv2.imwrite(jpg_path, result.aligned_crop)
    np.save(npy_path, result.embedding.astype(np.float32))
    _recent_unknowns.append((now, result.embedding))
    logger.info("Saved novel unknown face crop: %s", filename)


@router.post("/recognize/frame", response_model=RecognizeFrameResponse, tags=["stream"])
async def recognize_frame(
    image: UploadFile = File(..., description="JPG/PNG frame captured by the frontend"),
    camera_id: str = "local",
):
    if recognizer is None:
        raise HTTPException(status_code=503, detail="Recognizer not initialised.")

    contents = await image.read()
    frame = _decode_uploaded_frame(contents)
    started = time.monotonic()
    results = await recognizer.process_frame(frame)
    inference_ms = (time.monotonic() - started) * 1000.0

    faces: list[RecognizedFacePayload] = []
    for r in results:
        person_id = r.person_id
        await enqueue_detection(
            person_id=person_id,
            person_name=r.name,
            confidence=r.confidence,
            camera_id=camera_id,
        )

        if person_id is not None:
            from services.alert_service import alert_service

            alert_service.check_and_fire(
                person_id=person_id,
                person_name=r.name,
                confidence=r.confidence,
                camera_id=camera_id,
            )
        else:
            _save_unknown_face(r)

        faces.append(
            RecognizedFacePayload(
                name=r.name,
                person_id=person_id,
                confidence=round(r.confidence, 3),
                bbox=[int(v) for v in r.bbox.tolist()],
            )
        )

    return RecognizeFrameResponse(
        faces=faces,
        width=int(frame.shape[1]),
        height=int(frame.shape[0]),
        inference_ms=round(inference_ms, 2),
    )


class CameraStream:
    """
    Manages an OpenCV VideoCapture and broadcasts annotated frames to all
    connected WebSocket clients.
    """

    def __init__(self, recognizer: "FaceRecognizer") -> None:
        self.recognizer = recognizer
        self._cap: cv2.VideoCapture | None = None
        self._camera_index: int = settings.default_camera_index
        self._clients: set[WebSocket] = set()
        self._running = False
        self._loop_task: asyncio.Task | None = None
        self._latest_raw_frame = None  # For enrollment capture
        self._last_results: list = []   # Cached AI results for frame-skipping
        self._frame_counter: int = 0    # Counts frames to implement AI throttling
        self._recent_unknowns: list[tuple[float, np.ndarray]] = []  # For deduplicating unknowns

    def _open_camera(self, index: int) -> cv2.VideoCapture:
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.camera_frame_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.camera_frame_height)
        cap.set(cv2.CAP_PROP_FPS, settings.stream_fps)
        return cap

    def _process_unknown_face(self, frame: np.ndarray, result) -> None:
        now = time.time()
        # Clean up cache older than 1 hour
        self._recent_unknowns = [(t, e) for t, e in self._recent_unknowns if now - t < 3600]

        # Deduplication: check cosine similarity against recently saved unknowns
        is_novel = True
        for _, cached_emb in self._recent_unknowns:
            sim = np.dot(result.embedding, cached_emb) / (np.linalg.norm(result.embedding) * np.linalg.norm(cached_emb))
            if sim > 0.6:  # Similar enough to an already saved unknown
                is_novel = False
                break

        if is_novel:
            self._recent_unknowns.append((now, result.embedding))
            # Save crop with margin
            x1, y1, x2, y2 = map(int, result.bbox)
            h, w = frame.shape[:2]
            margin = 30
            x1, y1 = max(0, x1 - margin), max(0, y1 - margin)
            x2, y2 = min(w, x2 + margin), min(h, y2 + margin)
            crop = frame[y1:y2, x1:x2]

            if crop.size > 0:
                os.makedirs("data/unknowns", exist_ok=True)
                filename = f"unknown_{int(now * 1000)}"
                cv2.imwrite(f"data/unknowns/{filename}.jpg", crop)
                np.save(f"data/unknowns/{filename}.npy", result.embedding)
                logger.info("Saved novel unknown face crop: %s", filename)

    def set_camera(self, index: int) -> None:
        """Switch to a different camera device."""
        if self._cap is not None:
            self._cap.release()
        self._camera_index = index
        self._cap = self._open_camera(index)
        logger.info("Switched to camera index %d", index)

    def get_latest_frame(self):
        """Return the most recent raw BGR frame (for enrollment)."""
        return self._latest_raw_frame

    async def start(self) -> None:
        if self._running:
            return
        self._cap = self._open_camera(self._camera_index)
        if not self._cap.isOpened():
            logger.error("Could not open camera index %d", self._camera_index)
            return
        self._running = True
        self._loop_task = asyncio.create_task(self._capture_loop())
        logger.info("Camera stream started on index %d", self._camera_index)

    async def stop(self) -> None:
        self._running = False
        if self._loop_task:
            self._loop_task.cancel()
        if self._cap:
            self._cap.release()
        logger.info("Camera stream stopped.")

    async def add_client(self, ws: WebSocket) -> None:
        self._clients.add(ws)
        logger.info("WS client connected. Total: %d", len(self._clients))

    async def remove_client(self, ws: WebSocket) -> None:
        self._clients.discard(ws)
        logger.info("WS client disconnected. Total: %d", len(self._clients))

    async def _capture_loop(self) -> None:
        interval = 1.0 / settings.stream_fps
        prev_time = time.monotonic()
        # Run AI inference only every N frames to reduce CPU load.
        # Intermediate frames reuse the last known bounding boxes.
        inference_every = settings.inference_every

        while self._running:
            if not self._clients:
                await asyncio.sleep(0.05)
                continue

            loop_start = time.monotonic()

            # Read frame (blocking — run in thread pool to avoid blocking event loop)
            ret, frame = await asyncio.get_event_loop().run_in_executor(
                None, self._cap.read
            )
            if not ret or frame is None:
                await asyncio.sleep(0.05)
                continue

            self._latest_raw_frame = frame
            self._frame_counter += 1

            # Run AI inference only on every Nth frame
            if self._frame_counter % inference_every == 0:
                results = await self.recognizer.process_frame(frame)
                self._last_results = results

                # Log detections to DB (debounced)
                for r in results:
                    if r.person_id:
                        await enqueue_detection(
                            person_id=r.person_id,
                            person_name=r.name,
                            confidence=r.confidence,
                            camera_id=f"cam{self._camera_index}",
                        )
                        # Trigger any configured alerts
                        from services.alert_service import alert_service
                        alert_service.check_and_fire(
                            person_id=r.person_id,
                            person_name=r.name,
                            confidence=r.confidence,
                            camera_id=f"cam{self._camera_index}"
                        )
                    else:
                        # Log unknown to DB, then process crop saving
                        await enqueue_detection(
                            person_id=None,
                            person_name="Unknown",
                            confidence=r.confidence,
                            camera_id=f"cam{self._camera_index}",
                        )
                        self._process_unknown_face(frame, r)
            else:
                # Reuse last known results — no AI cost this frame
                results = self._last_results

            # Draw annotations
            annotated = draw_faces(frame, results)

            # Encode to base64 JPEG
            img_data = frame_to_base64(annotated)

            # Build message
            now = time.monotonic()
            fps = 1.0 / max(now - prev_time, 1e-6)
            prev_time = now

            faces_payload = [
                {
                    "name": r.name,
                    "person_id": r.person_id,
                    "confidence": round(r.confidence, 3),
                    "bbox": r.bbox.tolist(),
                }
                for r in results
            ]

            message = json.dumps(
                {
                    "type": "frame",
                    "data": img_data,
                    "faces": faces_payload,
                    "fps": round(fps, 1),
                }
            )

            # Broadcast to all clients
            dead_clients = set()
            for ws in self._clients.copy():
                try:
                    await ws.send_text(message)
                except Exception:
                    dead_clients.add(ws)
            for ws in dead_clients:
                await self.remove_client(ws)

            # Pace to target FPS
            elapsed = time.monotonic() - loop_start
            sleep_time = max(0.0, interval - elapsed)
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)


# Singleton — populated in main.py lifespan
camera_stream: CameraStream | None = None


@router.websocket("/ws/stream")
async def websocket_stream(websocket: WebSocket):
    await websocket.accept()
    if camera_stream is None:
        await websocket.close(code=1011, reason="Stream not initialised")
        return

    await camera_stream.add_client(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)

            if msg.get("type") == "set_camera":
                idx = int(msg.get("index", 0))
                camera_stream.set_camera(idx)

            elif msg.get("type") == "capture_frame":
                # Return the latest raw frame for enrollment preview
                frame = camera_stream.get_latest_frame()
                if frame is not None:
                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "capture",
                                "data": frame_to_base64(frame),
                            }
                        )
                    )

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.error("WebSocket error: %s", exc)
    finally:
        await camera_stream.remove_client(websocket)
