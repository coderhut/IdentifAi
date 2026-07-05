# FaceID - Face Detection & Recognition Desktop App

FaceID is a Windows desktop app for real-time face detection, recognition,
enrollment, alerts, detection logs, unknown-face review, RTSP/IP camera sources,
and recorded-video processing.

The app uses an Electron frontend for the local camera preview, a FastAPI Python
backend for AI inference, InsightFace pretrained ONNX models, FAISS vector
search, and PostgreSQL storage.

## Features

- Local live camera preview in Electron with face boxes drawn on a canvas overlay.
- CUDA-backed face detection and recognition through ONNX Runtime when available.
- Enroll people from the live camera or from uploaded image files.
- Add multiple face angles per person from an inline camera preview.
- Show enrolled people with embedding/sample counts.
- Identify known people in real time and show confidence scores.
- Log detections with person, confidence, camera, and timestamp.
- Create alert rules for specific people.
- Windows toast notifications when alert rules fire.
- Per-rule cooldowns to avoid repeated alert spam.
- `Alert Next Detection` button to clear cooldown and fire on the next matching detection.
- Alert history page.
- Unknown-face review page with saved crops.
- Enroll or discard unknown face captures.
- Local camera switching in the Electron UI.
- RTSP/IP camera source management with add/edit/test/start/stop/pause/delete controls.
- Live Feed can switch between the local webcam and a selected RTSP source preview.
- Dashboard with source status, latest snapshots, runtime health, and CSV export links.
- Recorded video file processing with progress, cancellation, and event evidence.
- Event evidence browser for saved face crops and frame snapshots.
- Settings page with storage summary and manual retention cleanup.
- Electron startup readiness checks for the backend.
- Model switch path from `buffalo_l` to `antelopev2`.

## Hardware Requirements

Minimum practical setup:

- Windows 10/11 PC or laptop.
- 4-core CPU.
- 8 GB RAM.
- Webcam or USB camera.
- 5 GB free disk space for app dependencies, database, and model files.

Recommended setup:

- Windows 11.
- NVIDIA RTX GPU with current NVIDIA drivers.
- 16 GB RAM or more.
- CUDA-capable ONNX Runtime environment.
- SSD storage.
- 720p or 1080p webcam.

High-performance tested target:

- NVIDIA GeForce RTX 5090 Laptop GPU.
- NVIDIA driver exposing CUDA support.
- `CUDAExecutionProvider` available in ONNX Runtime.
- Optional TensorRT runtime. If TensorRT is advertised but `nvinfer_10.dll` is
  not loadable, the app automatically skips TensorRT and uses CUDA.

## Software Requirements

- Python 3.10+.
- Node.js 20+.
- Docker Desktop for PostgreSQL.
- NVIDIA GPU driver for CUDA acceleration.
- Python packages from `backend/requirements.txt`.
- Frontend packages from `frontend/package.json`.

## Architecture

```text
Electron renderer
  - owns the live webcam preview with navigator.mediaDevices
  - captures a downscaled JPG frame every few hundred milliseconds
  - draws recognition metadata on a canvas overlay

FastAPI backend
  - receives sampled frames at POST /recognize/frame
  - runs InsightFace detection/recognition with ONNX Runtime
  - searches enrolled embeddings through FAISS
  - owns backend RTSP/video processing workers
  - logs detections and fires alert rules
  - returns metadata only: boxes, names, confidence, timing

PostgreSQL
  - persons
  - embeddings
  - detection logs
  - alert rules
  - alert logs
  - video sources
  - processing jobs
  - event evidence metadata
```

This avoids the CPU-heavy approach of streaming every video frame from Python as
base64 JSON. Electron displays the live camera locally; Python only processes
sampled inference frames.

## Quick Start

### 1. Start PostgreSQL

```powershell
cd D:\desktop-apps\face-detection
docker-compose up -d
```

PostgreSQL runs on port `5432` with:

- User: `faceuser`
- Password: `facepass`
- Database: `db_face_detections`

### 2. Start the Backend

```powershell
cd D:\desktop-apps\face-detection\backend
.venv\Scripts\activate
python main.py
```

The API runs at:

- `http://127.0.0.1:8000`
- Swagger docs: `http://127.0.0.1:8000/docs`

### 3. Start the Frontend

```powershell
cd D:\desktop-apps\face-detection\frontend
npm start
```

The Electron app opens and connects to the backend.

## Configuration

Edit `backend/.env`. The values below reflect the current local `.env` profile.

| Key | Default | Description |
|---|---:|---|
| `DATABASE_URL` | project default | PostgreSQL connection string. |
| `INSIGHTFACE_MODEL` | `buffalo_l` | InsightFace model pack. Use `buffalo_l` or `antelopev2`. |
| `INSIGHTFACE_ROOT` | `models` | Local model storage root. |
| `ONNX_PROVIDERS` | `TensorrtExecutionProvider,CUDAExecutionProvider,DmlExecutionProvider,CPUExecutionProvider` | Provider preference order. |
| `TENSORRT_CACHE_PATH` | `data/tensorrt_engine_cache` | TensorRT cache directory. |
| `TENSORRT_FP16` | `true` | Enable FP16 TensorRT kernels when TensorRT is active. |
| `RECOGNITION_THRESHOLD` | `0.45` | Recognition similarity threshold. |
| `STREAM_FPS` | `15` | Legacy backend stream FPS; local preview no longer depends on this. |
| `STREAM_JPEG_QUALITY` | `55` | Legacy stream JPEG quality. |
| `INFERENCE_EVERY` | `5` | Legacy stream inference throttle. |
| `DEFAULT_CAMERA_INDEX` | `0` | Legacy backend camera index. |
| `CAMERA_FRAME_WIDTH` | `640` | Legacy backend camera width. |
| `CAMERA_FRAME_HEIGHT` | `360` | Legacy backend camera height. |
| `RTSP_DEFAULT_INFERENCE_FPS` | `2` | Sampled inference FPS for RTSP/IP sources. |
| `RTSP_SNAPSHOT_FPS` | `1` | Dashboard snapshot FPS for RTSP/IP sources. |
| `RTSP_PROBE_TIMEOUT_SECONDS` | `30` | Maximum time to wait when testing an RTSP source. |
| `MAX_LIVE_SOURCE_WORKERS` | `1` | Concurrent backend-owned live source workers. |
| `VIDEO_DEFAULT_INFERENCE_FPS` | `2` | Sampled inference FPS for recorded videos. |
| `MAX_VIDEO_JOB_WORKERS` | `1` | Concurrent recorded-video processing jobs. |
| `EVENT_EVIDENCE_DIR` | `data/event_evidence` | Saved event crops and frame snapshots. |
| `VIDEO_UPLOAD_DIR` | `data/video_uploads` | Uploaded recorded-video files. |
| `RTSP_SNAPSHOT_DIR` | `data/rtsp_snapshots` | Latest dashboard snapshots for RTSP sources. |
| `FAISS_INDEX_PATH` | `data/gallery.index` | FAISS index path. |
| `HOST` | `127.0.0.1` | Backend host. |
| `PORT` | `8000` | Backend port. |

## GPU Runtime Notes

Check available ONNX Runtime providers:

```powershell
cd D:\desktop-apps\face-detection\backend
.venv\Scripts\activate
python -c "import onnxruntime as ort; print(ort.get_available_providers())"
```

Good CUDA setup:

```text
['CUDAExecutionProvider', 'CPUExecutionProvider']
```

TensorRT plus CUDA may appear as:

```text
['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider']
```

TensorRT must also be loadable at runtime. On Windows, `nvinfer_10.dll` must be
available on `PATH`. If it is missing, the app logs a warning and falls back to
CUDA instead of accidentally running on CPU.

The `/health` endpoint reports the providers selected by the app:

```json
{
  "status": "ok",
  "model": "buffalo_l",
  "onnx_providers": ["CUDAExecutionProvider", "CPUExecutionProvider"]
}
```

## Main Workflows

### Enroll a Person

1. Open `Enroll Person`.
2. Enter a name.
3. Use the current camera frame or upload an image.
4. Click `Enroll Person`.

### Add Face Angles

1. Open `Persons`.
2. Click `Add Angle` for a person.
3. Use the inline live preview to position the face.
4. Click `Capture`.
5. Click `Save Angle`.

### Create an Alert

1. Open `Alerts`.
2. Select an enrolled person.
3. Set a label and cooldown.
4. Click `Add Rule`.

Alerts fire when that person is detected. Cooldown defaults to 300 seconds.
Click `Alert Next Detection` to clear the cooldown for a rule so the next
matching detection can alert immediately.

### Review Unknowns

1. Let an unknown face appear in the live feed.
2. Open `Review Unknowns`.
3. Enter a name and click `Enroll`, or click `Discard`.

### Add an RTSP/IP Camera

1. Open `Sources`.
2. Enter a camera name and RTSP URL.
3. Click `Test`.
4. Click `Add`.
5. Use `Edit`, `Pause`, or `Enable` when source details change.
6. Click `Start` to begin sampled recognition.
7. Open `Dashboard` to watch source status and latest snapshots.

### View an RTSP Source Live

1. Open `Live Feed`.
2. Use the feed selector to choose an RTSP source instead of a local camera.
3. The local webcam preview stops and the selected source is shown through MJPEG.
4. Switch back to a local camera from the same selector when needed.

### Process a Recorded Video

1. Open `Video Jobs`.
2. Choose a video file.
3. Keep inference FPS at `2` for the best laptop balance, or raise it for more coverage.
4. Click `Process File`.
5. Open `Events` to review saved detections.

### Clean Up Generated Data

1. Open `Settings`.
2. Review generated storage by directory.
3. Set the retention window.
4. Click `Run Cleanup`.

## API Highlights

- `GET /health`
- `POST /recognize/frame`
- `POST /enroll/frame`
- `POST /enroll/upload`
- `POST /enroll/{person_id}/add-angle/frame`
- `GET /persons/`
- `DELETE /persons/{person_id}`
- `GET /logs/`
- `DELETE /logs/`
- `GET /alerts/rules`
- `POST /alerts/rules`
- `PATCH /alerts/rules/{rule_id}/toggle`
- `POST /alerts/rules/{rule_id}/reset-cooldown`
- `DELETE /alerts/rules/{rule_id}`
- `GET /alerts/log`
- `GET /unknowns`
- `GET /unknowns/{unknown_id}/image`
- `POST /unknowns/{unknown_id}/enroll`
- `DELETE /unknowns/{unknown_id}`
- `GET /sources`
- `POST /sources`
- `POST /sources/test`
- `POST /sources/{source_id}/start`
- `POST /sources/{source_id}/stop`
- `GET /sources/{source_id}/snapshot`
- `GET /video-jobs`
- `POST /video-jobs/upload`
- `POST /video-jobs/{job_id}/cancel`
- `GET /events`
- `GET /metrics/runtime`
- `GET /exports/detections.csv`
- `GET /exports/alerts.csv`
- `GET /maintenance/storage`
- `POST /maintenance/cleanup`

## Model Upgrade

To switch to `antelopev2`:

```env
INSIGHTFACE_MODEL=antelopev2
```

Restart the backend after changing the model.

Important: embeddings from `buffalo_l` and `antelopev2` are not compatible.
Re-enroll people after switching models.

## Project Structure

```text
face-detection/
  backend/
    database/
    engine/
    routers/
    services/
    utils/
    main.py
    requirements.txt
  frontend/
    renderer/
      css/
      js/
      index.html
    main.js
    preload.js
  nsr-docs/
  docker-compose.yml
  README.md
```

## Current Status

- Phase 1: complete.
- Phase 2: implemented in code.
- Phase 3: implemented in code: RTSP source management, source dashboard,
  recorded-video jobs, event evidence, runtime metrics, CSV export, retention
  cleanup, and backend startup readiness checks.
- Manual end-to-end validation still depends on your local webcam, enrolled
  people, Windows notifications, RTSP/video files, and live database state.
