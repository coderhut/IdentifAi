/** logs.js - detection log page */

const logsTbody = document.getElementById("logs-tbody");
const logFilterName = document.getElementById("log-filter-name");

async function loadLogs() {
  logsTbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">Loading...</td></tr>`;
  try {
    const logs = await FaceAPI.getLogs(500);
    const filter = logFilterName.value.trim().toLowerCase();
    const filtered = filter
      ? logs.filter((log) => log.person_name?.toLowerCase().includes(filter))
      : logs;

    if (filtered.length === 0) {
      logsTbody.innerHTML = `
        <tr><td colspan="7">
          <div class="empty-state">
            <h3>No detections yet</h3>
            <p>Detection events will appear here as the camera runs.</p>
          </div>
        </td></tr>`;
      return;
    }

    logsTbody.innerHTML = filtered
      .map(
        (log) => `
      <tr class="${!log.person_id ? "log-entry-unknown" : ""}">
        <td style="color:var(--text-muted); font-size:12px;">${log.id}</td>
        <td>
          ${
            log.person_id
              ? `<span style="font-weight:600;">${escapeHtml(log.person_name ?? "-")}</span>`
              : `<span class="badge badge-unknown">Unknown</span>`
          }
        </td>
        <td>${log.confidence ? `${(log.confidence * 100).toFixed(0)}%` : "-"}</td>
        <td style="color:var(--text-muted); font-size:12px;">${log.camera_id ?? "-"}</td>
        <td style="color:var(--text-muted); font-size:12px;">${log.source_id ?? "-"}</td>
        <td style="color:var(--text-muted); font-size:12px;">${log.job_id ?? "-"}</td>
        <td style="color:var(--text-muted); font-size:12px;">${formatDate(log.detected_at)}</td>
      </tr>`
      )
      .join("");
  } catch (err) {
    showToast("Load Error", err.message, "error");
  }
}

window.loadLogs = loadLogs;

document.getElementById("btn-refresh-logs").addEventListener("click", loadLogs);
document.getElementById("btn-apply-filter").addEventListener("click", loadLogs);

document.getElementById("btn-clear-logs").addEventListener("click", async () => {
  if (!confirm("Clear all detection logs? This cannot be undone.")) return;
  try {
    await FaceAPI.clearLogs();
    showToast("Cleared", "All detection logs have been deleted.", "info");
    await loadLogs();
  } catch (err) {
    showToast("Error", err.message, "error");
  }
});

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function formatDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  return `${d.toLocaleDateString()} ${d.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  })}`;
}
