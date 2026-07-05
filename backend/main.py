"""
main.py
-------
FastAPI application entry point.

Startup sequence
----------------
1. Connect to PostgreSQL and create tables if absent.
2. Load InsightFace model (buffalo_l by default).
3. Rebuild FAISS gallery from all stored embeddings.
4. Expose recognizer for frontend-sampled inference.
5. Register all routers.

Shutdown sequence
-----------------
1. Stop background tasks.
2. Dispose DB engine.
"""

from __future__ import annotations

import asyncio
import ctypes
import ctypes.util
import logging
import os
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from config import settings
from database.connection import init_db, engine, AsyncSessionLocal
from database.models import Embedding, Person
from engine.detector import FaceDetector
from engine.embedder import FaceEmbedder
from engine.gallery import gallery
from engine.recognizer import FaceRecognizer
from logger_service import detection_logger_loop
from routers import (
    alerts,
    cameras,
    enroll,
    events,
    exports,
    logs,
    maintenance,
    metrics,
    persons,
    sources,
    stream as stream_router,
    unknowns,
    video_jobs,
)
from services.metrics_service import metrics_service
from services.rtsp_worker import source_worker_manager
from services.video_job_service import video_job_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

selected_onnx_providers: list[str] = []
selected_onnx_provider_options: list[dict[str, str]] = []


def _provider_options_for(provider: str) -> dict[str, str]:
    if provider == "TensorrtExecutionProvider":
        os.makedirs(settings.tensorrt_cache_path, exist_ok=True)
        return {
            "trt_engine_cache_enable": "1",
            "trt_engine_cache_path": settings.tensorrt_cache_path,
            "trt_timing_cache_enable": "1",
            "trt_timing_cache_path": settings.tensorrt_cache_path,
            "trt_fp16_enable": "1" if settings.tensorrt_fp16 else "0",
        }
    if provider == "CUDAExecutionProvider":
        return {"device_id": "0"}
    return {}


def _is_provider_loadable(provider: str) -> bool:
    if provider != "TensorrtExecutionProvider":
        return True

    try:
        if os.name == "nt":
            ctypes.WinDLL("nvinfer_10.dll")
        else:
            ctypes.CDLL(ctypes.util.find_library("nvinfer") or "libnvinfer.so")
    except OSError as exc:
        logger.warning(
            "TensorRT provider is advertised by ONNX Runtime, but TensorRT "
            "runtime libraries are not loadable (%s). Skipping TensorRT and "
            "falling back to CUDA/other providers.",
            exc,
        )
        return False
    return True


def _select_onnx_runtime() -> tuple[list[str], list[dict[str, str]]]:
    """Choose the fastest installed ONNX Runtime providers in configured order."""
    import onnxruntime as ort

    requested = [
        provider.strip()
        for provider in settings.onnx_providers.split(",")
        if provider.strip()
    ]

    available = ort.get_available_providers()

    nvidia_provider_available = any(
        provider in available
        for provider in ("TensorrtExecutionProvider", "CUDAExecutionProvider")
    )

    if nvidia_provider_available and hasattr(ort, "preload_dlls"):
        try:
            ort.preload_dlls()
        except Exception as exc:  # pragma: no cover - depends on local CUDA install
            logger.warning("Could not preload ONNX Runtime CUDA DLLs: %s", exc)
        available = ort.get_available_providers()
    selected = [
        provider
        for provider in requested
        if provider in available and _is_provider_loadable(provider)
    ]

    if not selected and "CPUExecutionProvider" in available:
        selected = ["CPUExecutionProvider"]

    if not selected:
        raise RuntimeError(
            "No usable ONNX Runtime execution providers found. "
            f"Requested={requested}, available={available}"
        )

    provider_options = [_provider_options_for(provider) for provider in selected]

    logger.info("ONNX Runtime providers available: %s", available)
    logger.info("ONNX Runtime providers selected: %s", selected)
    logger.info("ONNX Runtime provider options selected: %s", provider_options)
    return selected, provider_options


async def _load_insightface_app():
    """Load and prepare the InsightFace FaceAnalysis model."""
    import insightface
    from insightface.app import FaceAnalysis

    os.makedirs(settings.insightface_root, exist_ok=True)
    global selected_onnx_providers, selected_onnx_provider_options
    selected_onnx_providers, selected_onnx_provider_options = _select_onnx_runtime()
    metrics_service.set_runtime(
        onnx_providers=selected_onnx_providers,
        onnx_provider_options=selected_onnx_provider_options,
        tensorrt_active="TensorrtExecutionProvider" in selected_onnx_providers,
        cuda_active="CUDAExecutionProvider" in selected_onnx_providers,
        cpu_active=selected_onnx_providers == ["CPUExecutionProvider"],
        model=settings.insightface_model,
        tensorrt_cache_path=settings.tensorrt_cache_path,
    )
    app = FaceAnalysis(
        name=settings.insightface_model,
        root=settings.insightface_root,
        providers=selected_onnx_providers,
        provider_options=selected_onnx_provider_options,
    )
    app.prepare(ctx_id=0, det_size=settings.detection_size)
    logger.info(
        "InsightFace model '%s' loaded successfully.", settings.insightface_model
    )
    return app


async def _rebuild_gallery() -> None:
    """Load all embeddings from PostgreSQL and populate the FAISS index."""
    async with AsyncSessionLocal() as db:
        stmt = (
            select(Embedding, Person.name)
            .join(Person, Embedding.person_id == Person.id)
        )
        result = await db.execute(stmt)
        rows = result.all()

    tuples = [
        (emb.person_id, name, np.array(emb.embedding, dtype=np.float32))
        for emb, name in rows
    ]
    await gallery.rebuild(tuples)
    logger.info("Gallery rebuilt with %d embeddings.", len(tuples))

    # Load Alert Rules
    from services.alert_service import alert_service
    await alert_service.reload_rules()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---- Startup ----
    logger.info("Starting Face Detection backend…")

    # 1. Database
    await init_db()
    logger.info("Database tables ready.")

    # 2. AI models
    face_app = await _load_insightface_app()
    detector = FaceDetector(face_app)
    embedder = FaceEmbedder(face_app)

    # 3. Gallery
    await _rebuild_gallery()

    # 4. Recognizer for frontend-sampled inference frames
    recognizer = FaceRecognizer(detector, embedder, gallery)
    stream_router.recognizer = recognizer
    source_worker_manager.configure(recognizer)
    video_job_manager.configure(recognizer)

    # 5. Start detection logger background task
    logger_task = asyncio.create_task(detection_logger_loop())

    # 6. Store data directory
    os.makedirs(os.path.dirname(settings.faiss_index_path), exist_ok=True)
    os.makedirs(settings.event_evidence_dir, exist_ok=True)
    os.makedirs(settings.video_upload_dir, exist_ok=True)
    os.makedirs(settings.rtsp_snapshot_dir, exist_ok=True)

    logger.info("Backend ready. Listening on %s:%d", settings.host, settings.port)
    yield

    # ---- Shutdown ----
    logger.info("Shutting down…")
    await source_worker_manager.stop_all()
    await video_job_manager.stop_all()
    logger_task.cancel()
    await engine.dispose()
    logger.info("Shutdown complete.")


app = FastAPI(
    title="Face Detection API",
    description="Real-time face detection and recognition backend.",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow Electron renderer (file:// or localhost) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Routers ---
app.include_router(stream_router.router)
app.include_router(cameras.router)
app.include_router(persons.router)
app.include_router(enroll.router)
app.include_router(logs.router)
app.include_router(alerts.router)
app.include_router(unknowns.router)
app.include_router(sources.router)
app.include_router(video_jobs.router)
app.include_router(events.router)
app.include_router(exports.router)
app.include_router(maintenance.router)
app.include_router(metrics.router)


@app.get("/health", tags=["health"])
async def health():
    return {
        "status": "ok",
        "model": settings.insightface_model,
        "onnx_providers": selected_onnx_providers,
        "onnx_provider_options": selected_onnx_provider_options,
        "tensorrt_active": "TensorrtExecutionProvider" in selected_onnx_providers,
        "cuda_active": "CUDAExecutionProvider" in selected_onnx_providers,
        "cpu_active": selected_onnx_providers == ["CPUExecutionProvider"],
        "tensorrt_cache_path": settings.tensorrt_cache_path,
        "gallery_size": gallery.size(),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
        reload=False,
    )
