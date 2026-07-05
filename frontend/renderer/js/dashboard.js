/** dashboard.js - Phase 3 overview */

const runtimeMetricsEl = document.getElementById("runtime-metrics");
const dashboardSourcesEl = document.getElementById("dashboard-sources");

async function loadDashboard() {
  try {
    const [metrics, sources] = await Promise.all([
      FaceAPI.getRuntimeMetrics(),
      FaceAPI.getSources(),
    ]);
    renderRuntime(metrics.runtime ?? {});
    renderDashboardSources(sources);
    document.getElementById("export-detections-link").href = FaceAPI.getDetectionExportUrl();
    document.getElementById("export-alerts-link").href = FaceAPI.getAlertExportUrl();
  } catch (err) {
    showToast("Dashboard Error", err.message, "error");
  }
}

function renderRuntime(runtime) {
  const providers = runtime.onnx_providers?.join(", ") || "-";
  const providerBadge = runtime.tensorrt_active
    ? `<span class="badge badge-success">TensorRT</span>`
    : runtime.cuda_active
      ? `<span class="badge badge-success">CUDA</span>`
      : runtime.cpu_active
        ? `<span class="badge badge-danger">CPU</span>`
        : `<span class="badge badge-warning">Unknown</span>`;

  runtimeMetricsEl.innerHTML = `
    <div class="metric-row"><span>Provider</span><strong>${providerBadge}</strong></div>
    <div class="metric-row"><span>Model</span><strong>${escapeHtml(runtime.model ?? "-")}</strong></div>
    <div class="metric-row"><span>Providers</span><strong>${escapeHtml(providers)}</strong></div>
    <div class="metric-row"><span>TensorRT Cache</span><strong>${escapeHtml(runtime.tensorrt_cache_path ?? "-")}</strong></div>
  `;
}

function renderDashboardSources(sources) {
  if (!sources.length) {
    dashboardSourcesEl.innerHTML = `
      <div class="empty-state">
        <h3>No sources configured</h3>
        <p>Add an RTSP/IP camera from Sources.</p>
      </div>`;
    return;
  }

  dashboardSourcesEl.innerHTML = sources
    .map((source) => {
      const statusClass = source.status === "running" ? "badge-success" : source.status === "error" ? "badge-danger" : "badge-warning";
      const snapshot = source.has_snapshot
        ? `<img src="${FaceAPI.getSourceSnapshotUrl(source.id)}" alt="${escapeHtml(source.name)} snapshot" />`
        : `<div class="source-snapshot-placeholder">No snapshot</div>`;
      return `
        <div class="source-card">
          <div class="source-snapshot">${snapshot}</div>
          <div class="source-card-body">
            <div>
              <h3>${escapeHtml(source.name)}</h3>
              <p>${escapeHtml(source.redacted_uri ?? source.source_type)}</p>
            </div>
            <div class="table-actions">
              <span class="badge ${statusClass}">${escapeHtml(source.status)}</span>
              <span class="badge badge-accent">${source.recent_detections} detections</span>
            </div>
          </div>
        </div>`;
    })
    .join("");
}

window.loadDashboard = loadDashboard;
document.getElementById("btn-refresh-dashboard").addEventListener("click", loadDashboard);
