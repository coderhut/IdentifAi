/** settings.js - storage retention and cleanup */

(() => {
  const storageSummaryEl = document.getElementById("storage-summary");
  const storageTbody = document.getElementById("storage-tbody");
  const retentionInput = document.getElementById("cleanup-retention-days");
  const includeUploadsInput = document.getElementById("cleanup-video-uploads");
  const cleanupMessage = document.getElementById("cleanup-message");

  async function loadSettings() {
    storageTbody.innerHTML = `<tr><td colspan="4" style="text-align:center; color:var(--text-muted); padding:20px;">Loading...</td></tr>`;
    try {
      const summary = await FaceAPI.getStorageSummary();
      retentionInput.value = summary.retention_days;
      renderStorageSummary(summary);
      renderDirectories(summary.directories || []);
    } catch (err) {
      showToast("Settings Error", err.message, "error");
    }
  }

  function renderStorageSummary(summary) {
    const totalBytes = (summary.directories || []).reduce((sum, item) => sum + (item.bytes || 0), 0);
    storageSummaryEl.innerHTML = `
      <div class="metric-row"><span>Evidence Rows</span><strong>${summary.evidence_rows}</strong></div>
      <div class="metric-row"><span>Video Jobs</span><strong>${summary.job_rows}</strong></div>
      <div class="metric-row"><span>Total Data</span><strong>${formatBytes(totalBytes)}</strong></div>
      <div class="metric-row"><span>Retention</span><strong>${summary.retention_days} days</strong></div>
      <div class="metric-row"><span>Storage Limit</span><strong>${summary.max_evidence_storage_gb} GB</strong></div>
    `;
  }

  function renderDirectories(directories) {
    if (!directories.length) {
      storageTbody.innerHTML = `<tr><td colspan="4"><div class="empty-state"><p>No storage directories found.</p></div></td></tr>`;
      return;
    }

    storageTbody.innerHTML = directories
      .map((dir) => `
        <tr>
          <td style="overflow-wrap:anywhere;">${escapeSettingsHtml(dir.path)}</td>
          <td>${dir.files}</td>
          <td>${formatBytes(dir.bytes)}</td>
          <td><span class="badge ${dir.exists ? "badge-success" : "badge-warning"}">${dir.exists ? "exists" : "missing"}</span></td>
        </tr>`)
      .join("");
  }

  async function runCleanup() {
    const retentionDays = Number(retentionInput.value || 30);
    if (!confirm(`Delete generated files older than ${retentionDays} days?`)) return;

    cleanupMessage.textContent = "Cleanup running...";
    try {
      const result = await FaceAPI.runCleanup(retentionDays, includeUploadsInput.checked);
      cleanupMessage.textContent = `Deleted ${result.files_deleted} files, ${formatBytes(result.bytes_deleted)}, ${result.evidence_rows_deleted} evidence rows, ${result.job_rows_deleted} jobs.`;
      showToast("Cleanup Complete", cleanupMessage.textContent, "info", 6000);
      await loadSettings();
    } catch (err) {
      cleanupMessage.textContent = err.message;
      showToast("Cleanup Failed", err.message, "error");
    }
  }

  function formatBytes(bytes) {
    if (!bytes) return "0 B";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let value = bytes;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
      value /= 1024;
      unit += 1;
    }
    return `${value.toFixed(value >= 10 || unit === 0 ? 0 : 1)} ${units[unit]}`;
  }

  function escapeSettingsHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  window.loadSettings = loadSettings;
  document.getElementById("btn-refresh-settings").addEventListener("click", loadSettings);
  document.getElementById("btn-run-cleanup").addEventListener("click", runCleanup);
})();
