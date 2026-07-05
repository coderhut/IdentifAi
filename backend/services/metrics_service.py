from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class SourceMetrics:
    source_id: int
    sampled_frames: int = 0
    processed_frames: int = 0
    detections: int = 0
    dropped_frames: int = 0
    last_inference_ms: float | None = None
    avg_inference_ms: float | None = None
    last_decode_ms: float | None = None
    last_seen_at: float | None = None
    status: str = "idle"


@dataclass
class JobMetrics:
    job_id: int
    processed_frames: int = 0
    detections: int = 0
    last_inference_ms: float | None = None
    avg_inference_ms: float | None = None
    status: str = "queued"


class MetricsService:
    def __init__(self) -> None:
        self.source_metrics: dict[int, SourceMetrics] = {}
        self.job_metrics: dict[int, JobMetrics] = {}
        self.runtime: dict = {
            "onnx_providers": [],
            "onnx_provider_options": [],
            "tensorrt_active": False,
            "cuda_active": False,
            "cpu_active": False,
            "model": None,
            "started_at": time.time(),
        }

    def set_runtime(self, **kwargs) -> None:
        self.runtime.update(kwargs)

    def set_source_status(self, source_id: int, status: str) -> None:
        metrics = self.source_metrics.setdefault(source_id, SourceMetrics(source_id))
        metrics.status = status
        metrics.last_seen_at = time.time()

    def record_source_frame(
        self,
        source_id: int,
        inference_ms: float | None = None,
        decode_ms: float | None = None,
        detections: int = 0,
    ) -> None:
        metrics = self.source_metrics.setdefault(source_id, SourceMetrics(source_id))
        metrics.sampled_frames += 1
        metrics.processed_frames += 1
        metrics.detections += detections
        metrics.last_seen_at = time.time()
        if decode_ms is not None:
            metrics.last_decode_ms = round(decode_ms, 2)
        if inference_ms is not None:
            metrics.last_inference_ms = round(inference_ms, 2)
            metrics.avg_inference_ms = _rolling_avg(metrics.avg_inference_ms, inference_ms)

    def record_job_frame(
        self,
        job_id: int,
        inference_ms: float | None = None,
        detections: int = 0,
    ) -> None:
        metrics = self.job_metrics.setdefault(job_id, JobMetrics(job_id))
        metrics.processed_frames += 1
        metrics.detections += detections
        if inference_ms is not None:
            metrics.last_inference_ms = round(inference_ms, 2)
            metrics.avg_inference_ms = _rolling_avg(metrics.avg_inference_ms, inference_ms)

    def set_job_status(self, job_id: int, status: str) -> None:
        metrics = self.job_metrics.setdefault(job_id, JobMetrics(job_id))
        metrics.status = status

    def snapshot(self) -> dict:
        return {
            "runtime": self.runtime,
            "sources": {
                source_id: metrics.__dict__
                for source_id, metrics in self.source_metrics.items()
            },
            "jobs": {
                job_id: metrics.__dict__
                for job_id, metrics in self.job_metrics.items()
            },
        }


def _rolling_avg(current: float | None, value: float, weight: float = 0.15) -> float:
    if current is None:
        return round(value, 2)
    return round((current * (1.0 - weight)) + (value * weight), 2)


metrics_service = MetricsService()
