/**
 * stream.js
 * Owns local camera preview in the renderer and sends sampled frames to the
 * backend for face recognition metadata only.
 */

const INFERENCE_INTERVAL_MS = 500;
const CAPTURE_WIDTH = 640;
const CAPTURE_JPEG_QUALITY = 0.65;

let mediaStream = null;
let inferenceTimer = null;
let inferenceInFlight = false;
let latestFrameBlob = null;
let latestFrameDataUrl = null;
let currentDeviceId = "";

const feedVideo = document.getElementById("feed-video");
const overlayCanvas = document.getElementById("face-overlay");
const overlayCtx = overlayCanvas.getContext("2d");
const streamDot = document.getElementById("stream-dot");
const streamStatus = document.getElementById("stream-status");
const streamFps = document.getElementById("stream-fps");
const detectionCards = document.getElementById("detection-cards");
const captureCanvas = document.createElement("canvas");
const captureCtx = captureCanvas.getContext("2d", { willReadFrequently: false });

function setStreamStatus(state) {
  streamDot.className = `status-dot ${state}`;
  streamStatus.textContent =
    state === "live" ? "Live" : state === "connecting" ? "Connecting..." : "Disconnected";
}

function renderDetectionCards(faces) {
  if (!faces || faces.length === 0) {
    detectionCards.innerHTML = `
      <div class="empty-state" style="padding:24px 12px;">
        <span class="empty-icon">?</span>
        <p>No faces detected</p>
      </div>`;
    return;
  }

  detectionCards.innerHTML = faces
    .map(
      (f) => `
    <div class="face-card ${f.person_id ? "known" : "unknown"}">
      <div class="face-name">${f.name}</div>
      <div class="face-confidence">${
        f.person_id
          ? `Confidence: ${(f.confidence * 100).toFixed(0)}%`
          : "Not in gallery"
      }</div>
      ${
        f.person_id
          ? `<div class="confidence-bar">
               <div class="confidence-bar-fill" style="width:${(f.confidence * 100).toFixed(0)}%"></div>
             </div>`
          : ""
      }
    </div>`
    )
    .join("");
}

function resizeOverlay() {
  const rect = overlayCanvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  const width = Math.max(1, Math.round(rect.width * dpr));
  const height = Math.max(1, Math.round(rect.height * dpr));
  if (overlayCanvas.width !== width || overlayCanvas.height !== height) {
    overlayCanvas.width = width;
    overlayCanvas.height = height;
  }
  overlayCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function getContainRect(sourceWidth, sourceHeight) {
  const rect = overlayCanvas.getBoundingClientRect();
  const sourceAspect = sourceWidth / sourceHeight;
  const targetAspect = rect.width / rect.height;

  if (targetAspect > sourceAspect) {
    const height = rect.height;
    const width = height * sourceAspect;
    return { x: (rect.width - width) / 2, y: 0, width, height };
  }

  const width = rect.width;
  const height = width / sourceAspect;
  return { x: 0, y: (rect.height - height) / 2, width, height };
}

function drawOverlay(faces, sourceWidth, sourceHeight) {
  resizeOverlay();
  const rect = overlayCanvas.getBoundingClientRect();
  overlayCtx.clearRect(0, 0, rect.width, rect.height);

  if (!faces || faces.length === 0) return;

  const videoRect = getContainRect(sourceWidth, sourceHeight);
  const scaleX = videoRect.width / sourceWidth;
  const scaleY = videoRect.height / sourceHeight;

  overlayCtx.lineWidth = 2;
  overlayCtx.font = "13px system-ui, sans-serif";

  for (const face of faces) {
    const [x1, y1, x2, y2] = face.bbox;
    const x = videoRect.x + x1 * scaleX;
    const y = videoRect.y + y1 * scaleY;
    const w = (x2 - x1) * scaleX;
    const h = (y2 - y1) * scaleY;
    const color = face.person_id ? "#32dc32" : "#e66432";
    const label = face.person_id
      ? `${face.name} ${(face.confidence * 100).toFixed(0)}%`
      : "Unknown";

    overlayCtx.strokeStyle = color;
    overlayCtx.strokeRect(x, y, w, h);

    const metrics = overlayCtx.measureText(label);
    const labelWidth = metrics.width + 12;
    const labelHeight = 22;
    const labelY = Math.max(0, y - labelHeight);

    overlayCtx.fillStyle = "rgba(20,20,20,0.85)";
    overlayCtx.fillRect(x, labelY, labelWidth, labelHeight);
    overlayCtx.strokeRect(x, labelY, labelWidth, labelHeight);
    overlayCtx.fillStyle = "#fff";
    overlayCtx.fillText(label, x + 6, labelY + 15);
  }
}

async function frameToBlob() {
  if (!feedVideo.videoWidth || !feedVideo.videoHeight) {
    throw new Error("Camera frame is not ready yet.");
  }

  const scale = Math.min(1, CAPTURE_WIDTH / feedVideo.videoWidth);
  captureCanvas.width = Math.round(feedVideo.videoWidth * scale);
  captureCanvas.height = Math.round(feedVideo.videoHeight * scale);
  captureCtx.drawImage(feedVideo, 0, 0, captureCanvas.width, captureCanvas.height);

  return new Promise((resolve, reject) => {
    captureCanvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("Could not capture camera frame."))),
      "image/jpeg",
      CAPTURE_JPEG_QUALITY
    );
  });
}

async function captureCurrentFrame() {
  latestFrameBlob = await frameToBlob();
  latestFrameDataUrl = captureCanvas.toDataURL("image/jpeg", CAPTURE_JPEG_QUALITY);
  return { blob: latestFrameBlob, dataUrl: latestFrameDataUrl };
}

async function runInferenceOnce() {
  if (inferenceInFlight || feedVideo.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
    return;
  }

  inferenceInFlight = true;
  try {
    const { blob } = await captureCurrentFrame();
    const result = await FaceAPI.recognizeFrame(blob, "local-preview");
    drawOverlay(result.faces, result.width, result.height);
    renderDetectionCards(result.faces);
    streamFps.textContent = `${Math.round(result.inference_ms)} ms`;
  } catch (err) {
    console.error("[Stream] inference failed", err);
  } finally {
    inferenceInFlight = false;
  }
}

async function populateCameras() {
  const sel = document.getElementById("camera-select");
  const devices = await navigator.mediaDevices.enumerateDevices();
  const cameras = devices.filter((device) => device.kind === "videoinput");
  sel.innerHTML = cameras
    .map((camera, index) => {
      const label = camera.label || `Camera ${index}`;
      return `<option value="${camera.deviceId}">${label}</option>`;
    })
    .join("");

  if (currentDeviceId) {
    sel.value = currentDeviceId;
  }
}

async function startLocalCamera(deviceId = "") {
  setStreamStatus("connecting");

  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop());
  }

  const constraints = {
    video: {
      width: { ideal: 640 },
      height: { ideal: 360 },
      frameRate: { ideal: 30, max: 30 },
      ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
    },
    audio: false,
  };

  mediaStream = await navigator.mediaDevices.getUserMedia(constraints);
  const [track] = mediaStream.getVideoTracks();
  currentDeviceId = deviceId || track?.getSettings().deviceId || "";
  feedVideo.srcObject = mediaStream;
  await feedVideo.play();
  setStreamStatus("live");
  await populateCameras();

  clearInterval(inferenceTimer);
  inferenceTimer = setInterval(runInferenceOnce, INFERENCE_INTERVAL_MS);
  runInferenceOnce();
}

async function sendCaptureRequest() {
  const { blob, dataUrl } = await captureCurrentFrame();
  latestFrameBlob = blob;
  latestFrameDataUrl = dataUrl;

  const img = document.getElementById("enroll-preview-img");
  const placeholder = document.getElementById("enroll-placeholder");
  if (img && placeholder) {
    img.src = dataUrl;
    img.style.display = "block";
    placeholder.style.display = "none";
  }
}

async function getCurrentCameraFrameBlob() {
  await sendCaptureRequest();
  return latestFrameBlob;
}

window.captureCurrentCameraFrameBlob = getCurrentCameraFrameBlob;
window.attachCurrentCameraPreview = async (videoEl) => {
  if (!videoEl) return;
  if (!mediaStream) {
    await startLocalCamera(currentDeviceId);
  }
  videoEl.srcObject = mediaStream;
  await videoEl.play();
};

document.getElementById("btn-refresh-cameras").addEventListener("click", async () => {
  try {
    await populateCameras();
    showToast("Cameras Refreshed", "Camera list updated.", "info", 2000);
  } catch (e) {
    showToast("Camera Error", e.message, "error");
  }
});

document.getElementById("camera-select").addEventListener("change", async (e) => {
  try {
    await startLocalCamera(e.target.value);
  } catch (err) {
    showToast("Camera Error", err.message, "error");
    setStreamStatus("disconnected");
  }
});

document.getElementById("btn-capture-frame").addEventListener("click", async () => {
  try {
    await sendCaptureRequest();
    showToast("Captured", "Frame captured from live feed.", "success", 2000);
  } catch (err) {
    showToast("Capture Failed", err.message, "error");
  }
});

window.addEventListener("resize", () => drawOverlay([], 1, 1));

startLocalCamera().catch((err) => {
  console.error("[Stream] camera start failed", err);
  setStreamStatus("disconnected");
  showToast("Camera Error", err.message, "error");
});
