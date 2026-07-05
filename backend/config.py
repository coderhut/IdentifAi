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
