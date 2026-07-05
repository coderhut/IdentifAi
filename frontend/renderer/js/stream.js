/**
 * stream.js
 * Owns local camera preview in the renderer and sends sampled frames to the
 * backend for face recognition metadata only.
 */

const INFERENCE_INTERVAL_MS = 500;
const CAPTURE_WIDTH = 640;
const CAPTURE_JPEG_QUALITY = 0.65;
const MIN_FEED_ZOOM = 1;
const MAX_FEED_ZOOM = 3;
const FEED_ZOOM_STEP = 0.25;

let mediaStream = null;
let inferenceTimer = null;
let inferenceInFlight = false;
let latestFrameBlob = null;
let latestFrameDataUrl = null;
let currentDeviceId = "";
let currentFeedMode = "local";
let currentSourceId = null;
let feedZoom = 1;
let feedPanX = 0;
let feedPanY = 0;
let isPanningFeed = false;
let panStartX = 0;
let panStartY = 0;
let panOriginX = 0;
let panOriginY = 0;
let latestOverlayFaces = [];
let latestOverlaySourceWidth = 1;
let latestOverlaySourceHeight = 1;

const feedCanvasWrap = document.querySelector(".feed-canvas-wrap");
const feedVideo = document.getElementById("feed-video");
const sourcePreviewImg = document.getElementById("source-preview-img");
sourcePreviewImg.draggable = false;
const overlayCanvas = document.getElementById("face-overlay");
const overlayCtx = overlayCanvas.getContext("2d");
const streamDot = document.getElementById("stream-dot");
const streamStatus = document.getElementById("stream-status");
const streamFps = document.getElementById("stream-fps");
const detectionCards = document.getElementById("detection-cards");
const zoomOutBtn = document.getElementById("btn-zoom-out");
const zoomInBtn = document.getElementById("btn-zoom-in");
const zoomResetBtn = document.getElementById("btn-zoom-reset");
const zoomLabel = document.getElementById("feed-zoom-label");
const captureCanvas = document.createElement("canvas");
const captureCtx = captureCanvas.getContext("2d", { willReadFrequently: false });

function setStreamStatus(state) {
  streamDot.className = `status-dot ${state}`;
  streamStatus.textContent =
    state === "live" ? "Live" : state === "connecting" ? "Connecting..." : "Disconnected";
}

function clearOverlay() {
  drawOverlay([], 1, 1);
}

function applyFeedZoom() {
  const transform = `translate(${feedPanX}px, ${feedPanY}px) scale(${feedZoom})`;
  feedVideo.style.transform = transform;
  sourcePreviewImg.style.transform = transform;
  zoomLabel.textContent = `${Math.round(feedZoom * 100)}%`;
  zoomOutBtn.disabled = feedZoom <= MIN_FEED_ZOOM;
  zoomInBtn.disabled = feedZoom >= MAX_FEED_ZOOM;
  feedCanvasWrap.classList.toggle("is-zoomed", feedZoom > MIN_FEED_ZOOM);
}

function setFeedZoom(nextZoom) {
  feedZoom = Math.min(MAX_FEED_ZOOM, Math.max(MIN_FEED_ZOOM, nextZoom));
  if (feedZoom <= MIN_FEED_ZOOM) {
    feedPanX = 0;
    feedPanY = 0;
  } else {
    clampFeedPan();
  }
  applyFeedZoom();
  drawOverlay(latestOverlayFaces, latestOverlaySourceWidth, latestOverlaySourceHeight);
}

function resetFeedView() {
  feedZoom = 1;
  feedPanX = 0;
  feedPanY = 0;
  applyFeedZoom();
  drawOverlay(latestOverlayFaces, latestOverlaySourceWidth, latestOverlaySourceHeight);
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

function getBaseContainRect(sourceWidth, sourceHeight) {
  const rect = feedCanvasWrap.getBoundingClientRect();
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

function getContainRect(sourceWidth, sourceHeight) {
  const containedRect = getBaseContainRect(sourceWidth, sourceHeight);
  const zoomedWidth = containedRect.width * feedZoom;
  const zoomedHeight = containedRect.height * feedZoom;
  return {
    x: containedRect.x - (zoomedWidth - containedRect.width) / 2 + feedPanX,
    y: containedRect.y - (zoomedHeight - containedRect.height) / 2 + feedPanY,
    width: zoomedWidth,
    height: zoomedHeight,
  };
}

function getActiveSourceDimensions() {
  if (currentFeedMode === "source" && sourcePreviewImg.naturalWidth && sourcePreviewImg.naturalHeight) {
    return { width: sourcePreviewImg.naturalWidth, height: sourcePreviewImg.naturalHeight };
  }

  if (feedVideo.videoWidth && feedVideo.videoHeight) {
    return { width: feedVideo.videoWidth, height: feedVideo.videoHeight };
  }

  return {
    width: latestOverlaySourceWidth || 1,
    height: latestOverlaySourceHeight || 1,
  };
}

function clampFeedPan() {
  if (feedZoom <= MIN_FEED_ZOOM) {
    feedPanX = 0;
    feedPanY = 0;
    return;
  }

  const source = getActiveSourceDimensions();
  const containedRect = getBaseContainRect(source.width, source.height);
  const maxPanX = (containedRect.width * (feedZoom - 1)) / 2;
  const maxPanY = (containedRect.height * (feedZoom - 1)) / 2;
  feedPanX = Math.min(maxPanX, Math.max(-maxPanX, feedPanX));
  feedPanY = Math.min(maxPanY, Math.max(-maxPanY, feedPanY));
}

function drawOverlay(faces, sourceWidth, sourceHeight) {
  latestOverlayFaces = faces || [];
  latestOverlaySourceWidth = sourceWidth || 1;
  latestOverlaySourceHeight = sourceHeight || 1;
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
  const [devices, sources] = await Promise.all([
    navigator.mediaDevices.enumerateDevices(),
    FaceAPI.getSources().catch(() => []),
  ]);
  const cameras = devices.filter((device) => device.kind === "videoinput");
  const localOptions = cameras
    .map((camera, index) => {
      const label = camera.label || `Camera ${index}`;
      return `<option value="local:${camera.deviceId}">${label}</option>`;
    })
    .join("");

  const sourceOptions = sources
    .filter((source) => source.source_type === "rtsp" && source.enabled)
    .map((source) => `<option value="source:${source.id}">${escapeHtml(source.name)}</option>`)
    .join("");

  sel.innerHTML = `
    <optgroup label="Local cameras">
      ${localOptions || `<option value="local:">Default camera</option>`}
    </optgroup>
    <optgroup label="RTSP sources">
      ${sourceOptions || `<option value="" disabled>No RTSP sources</option>`}
    </optgroup>
  `;

  if (currentFeedMode === "source" && currentSourceId) {
    sel.value = `source:${currentSourceId}`;
  } else if (currentDeviceId) {
    sel.value = `local:${currentDeviceId}`;
  }
}

async function startLocalCamera(deviceId = "") {
  currentFeedMode = "local";
  currentSourceId = null;
  setStreamStatus("connecting");
  stopSourcePreview();
  feedVideo.style.display = "block";
  overlayCanvas.style.display = "block";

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

function stopLocalCamera() {
  clearInterval(inferenceTimer);
  inferenceTimer = null;
  inferenceInFlight = false;
  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop());
    mediaStream = null;
  }
  feedVideo.pause();
  feedVideo.srcObject = null;
}

function stopSourcePreview() {
  sourcePreviewImg.removeAttribute("src");
  sourcePreviewImg.style.display = "none";
}

async function startSourcePreview(sourceId) {
  currentFeedMode = "source";
  currentSourceId = sourceId;
  setStreamStatus("connecting");
  stopLocalCamera();
  clearOverlay();
  renderDetectionCards([]);
  feedVideo.style.display = "none";
  overlayCanvas.style.display = "none";
  sourcePreviewImg.style.display = "block";
  streamFps.textContent = "MJPEG";
  detectionCards.innerHTML = `
    <div class="empty-state" style="padding:24px 12px;">
      <span class="empty-icon">RTSP</span>
      <p>RTSP preview active. Recognition runs from the source worker.</p>
    </div>`;

  sourcePreviewImg.onload = () => {
    clampFeedPan();
    applyFeedZoom();
    setStreamStatus("live");
  };
  sourcePreviewImg.onerror = () => {
    setStreamStatus("disconnected");
    showToast("Source Preview Failed", "Could not load RTSP MJPEG preview.", "error");
  };
  sourcePreviewImg.src = FaceAPI.getSourceMjpegUrl(sourceId);
  await populateCameras();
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

zoomOutBtn.addEventListener("click", () => setFeedZoom(feedZoom - FEED_ZOOM_STEP));
zoomInBtn.addEventListener("click", () => setFeedZoom(feedZoom + FEED_ZOOM_STEP));
zoomResetBtn.addEventListener("click", resetFeedView);

feedCanvasWrap.addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    setFeedZoom(feedZoom + (e.deltaY < 0 ? FEED_ZOOM_STEP : -FEED_ZOOM_STEP));
  },
  { passive: false }
);

feedCanvasWrap.addEventListener("pointerdown", (e) => {
  const target = e.target instanceof Element ? e.target : null;
  if (e.button !== 0 || feedZoom <= MIN_FEED_ZOOM || target?.closest(".feed-zoom-controls")) {
    return;
  }

  isPanningFeed = true;
  panStartX = e.clientX;
  panStartY = e.clientY;
  panOriginX = feedPanX;
  panOriginY = feedPanY;
  feedCanvasWrap.classList.add("is-panning");
  feedCanvasWrap.setPointerCapture(e.pointerId);
});

feedCanvasWrap.addEventListener("pointermove", (e) => {
  if (!isPanningFeed) return;

  feedPanX = panOriginX + e.clientX - panStartX;
  feedPanY = panOriginY + e.clientY - panStartY;
  clampFeedPan();
  applyFeedZoom();
  drawOverlay(latestOverlayFaces, latestOverlaySourceWidth, latestOverlaySourceHeight);
});

function stopFeedPan(e) {
  if (!isPanningFeed) return;
  isPanningFeed = false;
  feedCanvasWrap.classList.remove("is-panning");
  if (e?.pointerId !== undefined && feedCanvasWrap.hasPointerCapture(e.pointerId)) {
    feedCanvasWrap.releasePointerCapture(e.pointerId);
  }
}

feedCanvasWrap.addEventListener("pointerup", stopFeedPan);
feedCanvasWrap.addEventListener("pointercancel", stopFeedPan);
feedCanvasWrap.addEventListener("lostpointercapture", stopFeedPan);

document.getElementById("camera-select").addEventListener("change", async (e) => {
  try {
    const value = e.target.value || "";
    if (value.startsWith("source:")) {
      await startSourcePreview(value.slice("source:".length));
    } else {
      await startLocalCamera(value.replace(/^local:/, ""));
    }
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

feedVideo.addEventListener("loadedmetadata", () => {
  clampFeedPan();
  applyFeedZoom();
});

window.addEventListener("resize", () => {
  clampFeedPan();
  applyFeedZoom();
  drawOverlay(latestOverlayFaces, latestOverlaySourceWidth, latestOverlaySourceHeight);
});

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

applyFeedZoom();

startLocalCamera().catch((err) => {
  console.error("[Stream] camera start failed", err);
  setStreamStatus("disconnected");
  showToast("Camera Error", err.message, "error");
});
