/**
 * api.js
 * Centralised fetch wrapper for the FastAPI backend.
 */

const API = window.APP_CONFIG?.apiBase ?? "http://127.0.0.1:8000";

async function apiFetch(path, options = {}) {
  const url = `${API}${path}`;
  try {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...options.headers },
      ...options,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail ?? `HTTP ${res.status}`);
    }
    if (res.status === 204) return null;
    return await res.json();
  } catch (err) {
    console.error(`[API] ${options.method ?? "GET"} ${path}:`, err.message);
    throw err;
  }
}

const FaceAPI = {
  /* Health */
  health: () => apiFetch("/health"),

  /* Cameras */
  getCameras: () => apiFetch("/cameras/"),

  /* Persons */
  getPersons: () => apiFetch("/persons/"),
  deletePerson: (id) => apiFetch(`/persons/${id}`, { method: "DELETE" }),

  /* Enroll from camera */
  enrollFromCamera: (name) =>
    apiFetch(`/enroll/?name=${encodeURIComponent(name)}`, { method: "POST" }),

  recognizeFrame: (blob, cameraId = "local") => {
    const form = new FormData();
    form.append("image", blob, "frame.jpg");
    return fetch(`${API}/recognize/frame?camera_id=${encodeURIComponent(cameraId)}`, {
      method: "POST",
      body: form,
    }).then(async (res) => {
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail ?? `HTTP ${res.status}`);
      }
      return res.json();
    });
  },

  enrollFromFrame: (name, blob) => {
    const form = new FormData();
    form.append("name", name);
    form.append("image", blob, "camera-frame.jpg");
    return fetch(`${API}/enroll/frame`, { method: "POST", body: form }).then(
      async (res) => {
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: res.statusText }));
          throw new Error(err.detail ?? `HTTP ${res.status}`);
        }
        return res.json();
      }
    );
  },

  addAngleFromFrame: (personId, blob) => {
    const form = new FormData();
    form.append("image", blob, "angle-frame.jpg");
    return fetch(`${API}/enroll/${personId}/add-angle/frame`, {
      method: "POST",
      body: form,
    }).then(async (res) => {
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail ?? `HTTP ${res.status}`);
      }
      return res.json();
    });
  },

  /* Enroll from file upload */
  enrollFromFile: (name, file) => {
    const form = new FormData();
    form.append("name", name);
    form.append("image", file);
    return fetch(`${API}/enroll/upload`, { method: "POST", body: form }).then(
      async (res) => {
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: res.statusText }));
          throw new Error(err.detail ?? `HTTP ${res.status}`);
        }
        return res.json();
      }
    );
  },

  /* Logs */
  getLogs: (limit = 200) => apiFetch(`/logs/?limit=${limit}`),
  clearLogs: () => apiFetch("/logs/", { method: "DELETE" }),

  /* Alerts */
  getAlertRules: () => apiFetch("/alerts/rules"),
  createAlertRule: (rule) =>
    apiFetch("/alerts/rules", { method: "POST", body: JSON.stringify(rule) }),
  toggleAlertRule: (id, enabled) =>
    apiFetch(`/alerts/rules/${id}/toggle?enabled=${enabled}`, { method: "PATCH" }),
  resetAlertCooldown: (id) =>
    apiFetch(`/alerts/rules/${id}/reset-cooldown`, { method: "POST" }),
  deleteAlertRule: (id) => apiFetch(`/alerts/rules/${id}`, { method: "DELETE" }),
  getAlertLog: (limit = 100) => apiFetch(`/alerts/log?limit=${limit}`),

  /* Unknown face review */
  getUnknowns: () => apiFetch("/unknowns"),
  getUnknownImageUrl: (id) => `${API}/unknowns/${encodeURIComponent(id)}/image`,
  enrollUnknown: (id, name) =>
    apiFetch(`/unknowns/${encodeURIComponent(id)}/enroll`, {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  discardUnknown: (id) =>
    apiFetch(`/unknowns/${encodeURIComponent(id)}`, { method: "DELETE" }),

  /* Phase 3 sources */
  getSources: () => apiFetch("/sources"),
  createSource: (source) =>
    apiFetch("/sources", { method: "POST", body: JSON.stringify(source) }),
  updateSource: (id, source) =>
    apiFetch(`/sources/${id}`, { method: "PATCH", body: JSON.stringify(source) }),
  deleteSource: (id) => apiFetch(`/sources/${id}`, { method: "DELETE" }),
  testSource: (uri) =>
    apiFetch("/sources/test", { method: "POST", body: JSON.stringify({ uri }) }),
  startSource: (id) => apiFetch(`/sources/${id}/start`, { method: "POST" }),
  stopSource: (id) => apiFetch(`/sources/${id}/stop`, { method: "POST" }),
  getSourceSnapshotUrl: (id) => `${API}/sources/${id}/snapshot?t=${Date.now()}`,
  getSourceMjpegUrl: (id) => `${API}/sources/${id}/mjpeg?t=${Date.now()}`,

  /* Phase 3 video jobs */
  getVideoJobs: () => apiFetch("/video-jobs"),
  createVideoJob: (job) =>
    apiFetch("/video-jobs", { method: "POST", body: JSON.stringify(job) }),
  uploadVideoJob: (file, inferenceFps = 2, autoStart = true) => {
    const form = new FormData();
    form.append("video", file);
    form.append("inference_fps", String(inferenceFps));
    form.append("auto_start", String(autoStart));
    return fetch(`${API}/video-jobs/upload`, { method: "POST", body: form }).then(
      async (res) => {
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: res.statusText }));
          throw new Error(err.detail ?? `HTTP ${res.status}`);
        }
        return res.json();
      }
    );
  },
  cancelVideoJob: (id) => apiFetch(`/video-jobs/${id}/cancel`, { method: "POST" }),

  /* Phase 3 events, exports, metrics */
  getEvents: (limit = 200) => apiFetch(`/events?limit=${limit}`),
  getEventImageUrl: (id, kind = "face") => `${API}/events/${id}/image/${kind}`,
  getRuntimeMetrics: () => apiFetch("/metrics/runtime"),
  getDetectionExportUrl: () => `${API}/exports/detections.csv`,
  getAlertExportUrl: () => `${API}/exports/alerts.csv`,

  /* Maintenance */
  getStorageSummary: () => apiFetch("/maintenance/storage"),
  runCleanup: (retentionDays, includeVideoUploads = true) =>
    apiFetch(
      `/maintenance/cleanup?retention_days=${encodeURIComponent(retentionDays)}&include_video_uploads=${includeVideoUploads}`,
      { method: "POST" }
    ),
};
