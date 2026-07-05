from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # --- Database ---
    database_url: str = Field(
        default="postgresql+asyncpg://faceuser:facepass@localhost:5432/db_face_detections",
        description="Async PostgreSQL connection string",
    )

    # --- InsightFace model ---
    insightface_model: str = Field(
        default="buffalo_l",
        description="InsightFace model pack name: buffalo_l or antelopev2",
    )
    insightface_root: str = Field(
        default="models",
        description="Directory where InsightFace model packs are stored",
    )
    detection_size: tuple[int, int] = Field(
        default=(320, 320),
        description="Input resolution for SCRFD detector (lower = faster, less accurate)",
    )
    onnx_providers: str = Field(
        default="TensorrtExecutionProvider,CUDAExecutionProvider,DmlExecutionProvider,CPUExecutionProvider",
        description=(
            "Comma-separated ONNX Runtime provider preference. "
            "TensorRT/CUDA are best for NVIDIA RTX GPUs; DirectML is Windows fallback."
        ),
    )
    tensorrt_cache_path: str = Field(
        default="data/tensorrt_engine_cache",
        description="Directory for cached TensorRT engines and timing data.",
    )
    tensorrt_fp16: bool = Field(
        default=True,
        description="Enable FP16 TensorRT kernels on RTX GPUs.",
    )

    # --- Recognition ---
    recognition_threshold: float = Field(
        default=0.45,
        description="Cosine similarity threshold (lower = stricter). Range 0.0–1.0",
    )
    max_face_distance: float = Field(
        default=0.55,
        description="FAISS L2 distance cutoff; faces beyond this are Unknown",
    )

    # --- Streaming ---
    stream_fps: int = Field(default=25, description="Target FPS for WebSocket stream")
    stream_jpeg_quality: int = Field(
        default=70, description="JPEG quality for WebSocket frames (1-100)"
    )
    inference_every: int = Field(
        default=3,
        description="Run AI inference on every Nth frame (1=every frame, 3=every 3rd). Higher = lower CPU.",
    )

    # --- Camera ---
    default_camera_index: int = Field(
        default=0, description="Default OpenCV camera device index"
    )
    camera_frame_width: int = Field(
        default=640, description="Requested camera capture width"
    )
    camera_frame_height: int = Field(
        default=360, description="Requested camera capture height"
    )

    # --- Phase 3 source processing ---
    rtsp_default_inference_fps: float = Field(
        default=2.0,
        description="Default sampled inference FPS for live RTSP/IP camera sources.",
    )
    rtsp_snapshot_fps: float = Field(
        default=1.0,
        description="Default dashboard snapshot FPS for live RTSP/IP camera sources.",
    )
    rtsp_probe_timeout_seconds: float = Field(
        default=30.0,
        description="Maximum seconds to wait while testing an RTSP/IP camera source.",
    )
    max_live_source_workers: int = Field(
        default=1,
        description="Maximum concurrent backend-owned live source workers.",
    )
    video_default_inference_fps: float = Field(
        default=2.0,
        description="Default sampled inference FPS for recorded video processing.",
    )
    max_video_job_workers: int = Field(
        default=1,
        description="Maximum concurrent recorded video processing jobs.",
    )

    # --- Phase 3 storage ---
    event_evidence_dir: str = Field(
        default="data/event_evidence",
        description="Directory for saved event face crops and frame snapshots.",
    )
    video_upload_dir: str = Field(
        default="data/video_uploads",
        description="Directory for uploaded video files.",
    )
    rtsp_snapshot_dir: str = Field(
        default="data/rtsp_snapshots",
        description="Directory for dashboard snapshots from live sources.",
    )
    event_retention_days: int = Field(
        default=30,
        description="Retention period for generated event evidence.",
    )
    max_evidence_storage_gb: float = Field(
        default=10.0,
        description="Soft storage warning threshold for generated evidence.",
    )

    # --- FAISS ---
    faiss_index_path: str = Field(
        default="data/gallery.index",
        description="Path to persist the FAISS index file",
    )
    embedding_dim: int = Field(
        default=512, description="Embedding dimension (512 for ArcFace/buffalo_l)"
    )

    # --- API ---
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8000)
    log_level: str = Field(default="info")


settings = Settings()
