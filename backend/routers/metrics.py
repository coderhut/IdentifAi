from __future__ import annotations

from fastapi import APIRouter

from services.metrics_service import metrics_service

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/runtime")
async def runtime_metrics():
    return metrics_service.snapshot()
