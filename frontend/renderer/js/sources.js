/** sources.js - RTSP/IP source management */

const sourcesTbody = document.getElementById("sources-tbody");
const sourceNameInput = document.getElementById("source-name");
const sourceUriInput = document.getElementById("source-uri");
const sourceFpsInput = document.getElementById("source-fps");
const sourceMessage = document.getElementById("source-message");
const sourceSubmitBtn = document.getElementById("btn-add-source");
const sourceCancelEditBtn = document.getElementById("btn-cancel-source-edit");
const sourceTestBtn = document.getElementById("btn-test-source");

let sourcesCache = [];
let editingSourceId = null;
let sourceTestTimer = null;

async function loadSources() {
  sourcesTbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:var(--text-muted); padding:20px;">Loading...</td></tr>`;
  try {
    sourcesCache = await FaceAPI.getSources();
    renderSources(sourcesCache);
  } catch (err) {
    showToast("Source Error", err.message, "error");
  }
}

function renderSources(sources) {
  if (!sources.length) {
    sourcesTbody.innerHTML = `
      <tr><td colspan="6">
        <div class="empty-state">
          <h3>No sources configured</h3>
          <p>Add an RTSP camera above to begin Phase 3 monitoring.</p>
        </div>
      </td></tr>`;
    return;
  }

  sourcesTbody.innerHTML = sources
    .map((source) => {
      const running = source.status === "running" || source.status === "connecting";
      const statusClass = source.status === "running" ? "badge-success" : source.status === "error" ? "badge-danger" : "badge-warning";
      const enabledBadge = source.enabled
        ? `<span class="badge badge-success">enabled</span>`
        : `<span class="badge badge-warning">paused</span>`;
      return `
        <tr>
          <td><strong>${escapeHtml(source.name)}</strong><br>${enabledBadge}</td>
          <td style="color:var(--text-muted); font-size:12px;">${escapeHtml(source.redacted_uri ?? "-")}</td>
          <td><span class="badge ${statusClass}">${escapeHtml(source.status)}</span></td>
          <td>${Number(source.inference_fps).toFixed(1)}</td>
          <td>${source.recent_detections}</td>
          <td>
            <div class="table-actions">
              ${
                running
                  ? `<button class="btn btn-secondary btn-sm" data-source-stop="${source.id}">Stop</button>`
                  : `<button class="btn btn-primary btn-sm" data-source-start="${source.id}">Start</button>`
              }
              <button class="btn btn-secondary btn-sm" data-source-edit="${source.id}">Edit</button>
              <button class="btn btn-secondary btn-sm" data-source-toggle="${source.id}" data-enabled="${source.enabled ? "false" : "true"}">${source.enabled ? "Pause" : "Enable"}</button>
              <button class="btn btn-danger btn-sm" data-source-delete="${source.id}">Delete</button>
            </div>
          </td>
        </tr>`;
    })
    .join("");
}

async function submitSource() {
  const name = sourceNameInput.value.trim();
  const uri = sourceUriInput.value.trim();
  const inferenceFps = Number(sourceFpsInput.value || 2);
  if (!name || !uri) {
    showToast("Missing Source", "Enter a name and RTSP URL.", "error");
    return;
  }

  try {
    if (editingSourceId) {
      await FaceAPI.updateSource(editingSourceId, {
        name,
        uri,
        inference_fps: inferenceFps,
      });
      showToast("Source Updated", "RTSP source has been updated.", "info");
      clearSourceForm();
    } else {
      await FaceAPI.createSource({
        name,
        uri,
        source_type: "rtsp",
        inference_fps: inferenceFps,
      });
      showToast("Source Added", "RTSP source has been saved.", "info");
      clearSourceForm();
    }
    await loadSources();
  } catch (err) {
    showToast(editingSourceId ? "Update Failed" : "Add Failed", err.message, "error");
  }
}

function editSource(sourceId) {
  const source = sourcesCache.find((item) => String(item.id) === String(sourceId));
  if (!source) return;
  editingSourceId = source.id;
  sourceNameInput.value = source.name;
  sourceUriInput.value = source.uri || "";
  sourceFpsInput.value = source.inference_fps || 2;
  sourceSubmitBtn.textContent = "Save";
  sourceCancelEditBtn.style.display = "inline-flex";
  sourceMessage.textContent = `Editing source #${source.id}`;
}

function clearSourceForm() {
  editingSourceId = null;
  sourceNameInput.value = "";
  sourceUriInput.value = "";
  sourceFpsInput.value = "2";
  sourceSubmitBtn.textContent = "Add";
  sourceCancelEditBtn.style.display = "none";
  sourceMessage.textContent = "";
}

async function testSource() {
  const uri = sourceUriInput.value.trim();
  if (!uri) {
    showToast("Missing URL", "Enter an RTSP URL to test.", "error");
    return;
  }
  startSourceTestCountdown(30);
  try {
    const result = await FaceAPI.testSource(uri);
    stopSourceTestCountdown();
    sourceMessage.textContent = result.ok
      ? `OK: ${result.width}x${result.height}, ${result.fps || 0} FPS, ${result.latency_ms} ms`
      : `Failed: ${result.message}`;
    showToast(result.ok ? "Source OK" : "Source Failed", result.message, result.ok ? "info" : "error");
  } catch (err) {
    stopSourceTestCountdown();
    sourceMessage.textContent = err.message;
    showToast("Test Failed", err.message, "error");
  }
}

function startSourceTestCountdown(seconds) {
  let remaining = seconds;
  sourceTestBtn.disabled = true;
  sourceSubmitBtn.disabled = true;
  sourceCancelEditBtn.disabled = true;
  sourceTestBtn.textContent = `Testing ${remaining}s`;
  sourceMessage.innerHTML = `<span class="spinner spinner-inline"></span> Trying RTSP connection, up to ${remaining} seconds...`;

  clearInterval(sourceTestTimer);
  sourceTestTimer = setInterval(() => {
    remaining = Math.max(0, remaining - 1);
    sourceTestBtn.textContent = `Testing ${remaining}s`;
    sourceMessage.innerHTML = `<span class="spinner spinner-inline"></span> Trying RTSP connection, up to ${remaining} seconds...`;
    if (remaining <= 0) {
      clearInterval(sourceTestTimer);
      sourceTestTimer = null;
    }
  }, 1000);
}

function stopSourceTestCountdown() {
  clearInterval(sourceTestTimer);
  sourceTestTimer = null;
  sourceTestBtn.disabled = false;
  sourceSubmitBtn.disabled = false;
  sourceCancelEditBtn.disabled = false;
  sourceTestBtn.textContent = "Test";
}

async function pollSourceStartup(sourceId, seconds = 30) {
  let remaining = seconds;
  while (remaining > 0) {
    sourceMessage.innerHTML = `<span class="spinner spinner-inline"></span> Starting source, waiting up to ${remaining} seconds...`;
    await sleep(2000);
    remaining = Math.max(0, remaining - 2);
    await loadSources();

    const source = sourcesCache.find((item) => String(item.id) === String(sourceId));
    if (!source) return;
    if (source.status === "running") {
      sourceMessage.textContent = `${source.name} is running.`;
      return;
    }
    if (source.status === "error") {
      sourceMessage.textContent = `${source.name} failed: ${source.last_error || "Could not connect."}`;
      showToast("Source Failed", source.last_error || "Could not connect.", "error", 6000);
      return;
    }
    if (source.status !== "connecting") {
      sourceMessage.textContent = `${source.name} status: ${source.status}`;
      return;
    }
  }

  await loadSources();
  const source = sourcesCache.find((item) => String(item.id) === String(sourceId));
  if (source?.status === "connecting") {
    sourceMessage.textContent = `${source.name} is still connecting. Refresh or stop the source if it does not finish.`;
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

sourcesTbody.addEventListener("click", async (event) => {
  const startId = event.target.dataset.sourceStart;
  const stopId = event.target.dataset.sourceStop;
  const editId = event.target.dataset.sourceEdit;
  const toggleId = event.target.dataset.sourceToggle;
  const deleteId = event.target.dataset.sourceDelete;

  try {
    if (editId) {
      editSource(editId);
      return;
    }
    if (startId) {
      await FaceAPI.startSource(startId);
      await pollSourceStartup(startId);
      return;
    }
    if (stopId) await FaceAPI.stopSource(stopId);
    if (toggleId) {
      await FaceAPI.updateSource(toggleId, { enabled: event.target.dataset.enabled === "true" });
    }
    if (deleteId && confirm("Delete this source?")) {
      if (String(editingSourceId) === String(deleteId)) clearSourceForm();
      await FaceAPI.deleteSource(deleteId);
    }
    await loadSources();
  } catch (err) {
    showToast("Source Action Failed", err.message, "error");
  }
});

window.loadSources = loadSources;
document.getElementById("btn-refresh-sources").addEventListener("click", loadSources);
sourceSubmitBtn.addEventListener("click", submitSource);
sourceCancelEditBtn.addEventListener("click", clearSourceForm);
sourceTestBtn.addEventListener("click", testSource);
