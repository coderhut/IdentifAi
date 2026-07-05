/** alert-log.js - fired alert history */

const alertLogTbody = document.getElementById("alert-log-tbody");

async function loadAlertLog() {
  alertLogTbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">Loading...</td></tr>`;
  try {
    const logs = await FaceAPI.getAlertLog(200);
    if (logs.length === 0) {
      alertLogTbody.innerHTML = `
        <tr><td colspan="7">
          <div class="empty-state">
            <span class="empty-icon">#</span>
            <h3>No alerts fired</h3>
            <p>Triggered alert rules will appear here.</p>
          </div>
        </td></tr>`;
      return;
    }

    alertLogTbody.innerHTML = logs
      .map(
        (log) => `
      <tr>
        <td><code style="color:var(--text-muted); font-size:12px;">#${log.id}</code></td>
        <td style="font-weight:600;">${escapeHtml(log.person_name)}</td>
        <td>${log.confidence != null ? `${Math.round(log.confidence * 100)}%` : "-"}</td>
        <td style="color:var(--text-muted); font-size:12px;">${escapeHtml(log.camera_id || "-")}</td>
        <td style="color:var(--text-muted); font-size:12px;">${log.source_id ?? "-"}</td>
        <td style="color:var(--text-muted); font-size:12px;">${log.job_id ?? "-"}</td>
        <td style="color:var(--text-muted); font-size:12px;">${formatDate(log.fired_at)}</td>
      </tr>`
      )
      .join("");
  } catch (err) {
    showToast("Alert Log Failed", err.message, "error");
  }
}

window.loadAlertLog = loadAlertLog;

document.getElementById("btn-refresh-alert-log").addEventListener("click", loadAlertLog);

function escapeHtml(str) {
  return String(str ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function formatDate(iso) {
  const d = new Date(iso);
  return d.toLocaleDateString() + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
