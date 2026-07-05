/** persons.js - persons management page */

const personsTbody = document.getElementById("persons-tbody");
const anglePanel = document.getElementById("angle-panel");
const angleVideo = document.getElementById("angle-video");
const angleTitle = document.getElementById("angle-title");
const angleSubtitle = document.getElementById("angle-subtitle");
const anglePreviewImg = document.getElementById("angle-preview-img");
const anglePreviewPlaceholder = document.getElementById("angle-preview-placeholder");
const angleCaptureBtn = document.getElementById("btn-angle-capture");
const angleSaveBtn = document.getElementById("btn-angle-save");
const angleCancelBtn = document.getElementById("btn-angle-cancel");

let pendingAnglePerson = null;
let pendingAngleBlob = null;

async function loadPersons() {
  personsTbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--text-muted); padding:20px;">Loading...</td></tr>`;
  try {
    const persons = await FaceAPI.getPersons();
    if (persons.length === 0) {
      personsTbody.innerHTML = `
        <tr><td colspan="5">
          <div class="empty-state">
            <span class="empty-icon">?</span>
            <h3>No persons enrolled</h3>
            <p>Go to Enroll Person to add your first identity.</p>
          </div>
        </td></tr>`;
      return;
    }

    personsTbody.innerHTML = persons
      .map(
        (p) => `
      <tr>
        <td><code style="color:var(--text-muted); font-size:12px;">#${p.id}</code></td>
        <td style="font-weight:600;">${escapeHtml(p.name)}</td>
        <td><span class="badge badge-accent">${p.embedding_count} sample${p.embedding_count !== 1 ? "s" : ""}</span></td>
        <td style="color:var(--text-muted); font-size:12px;">${formatDate(p.created_at)}</td>
        <td class="table-actions">
          <button class="btn btn-secondary btn-sm" onclick="addAngle(${p.id}, '${escapeHtml(p.name)}')">
            Add Angle
          </button>
          <button class="btn btn-danger btn-sm" onclick="deletePerson(${p.id}, '${escapeHtml(p.name)}')">
            Remove
          </button>
        </td>
      </tr>`
      )
      .join("");
  } catch (err) {
    showToast("Load Error", err.message, "error");
  }
}

window.loadPersons = loadPersons;

window.deletePerson = async (id, name) => {
  if (!confirm(`Remove '${name}' from the gallery? This cannot be undone.`)) return;
  try {
    await FaceAPI.deletePerson(id);
    showToast("Removed", `'${name}' has been deleted.`, "info");
    await loadPersons();
    window.refreshGalleryCount?.();
  } catch (err) {
    showToast("Delete Failed", err.message, "error");
  }
};

window.addAngle = async (id, name) => {
  try {
    pendingAnglePerson = { id, name };
    pendingAngleBlob = null;
    angleTitle.textContent = `Add Angle: ${name}`;
    angleSubtitle.textContent = "Position the face in the preview, capture, then save.";
    anglePreviewImg.style.display = "none";
    anglePreviewImg.removeAttribute("src");
    anglePreviewPlaceholder.style.display = "flex";
    angleSaveBtn.disabled = true;
    anglePanel.style.display = "grid";
    await window.attachCurrentCameraPreview?.(angleVideo);
    anglePanel.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (err) {
    showToast("Add Angle Failed", err.message, "error");
  }
};

document.getElementById("btn-refresh-persons").addEventListener("click", loadPersons);

angleCaptureBtn.addEventListener("click", async () => {
  try {
    const frame = await window.captureCurrentCameraFrameBlob?.();
    if (!frame) throw new Error("No camera frame available.");
    pendingAngleBlob = frame;
    const url = URL.createObjectURL(frame);
    if (anglePreviewImg.src) URL.revokeObjectURL(anglePreviewImg.src);
    anglePreviewImg.src = url;
    anglePreviewImg.style.display = "block";
    anglePreviewPlaceholder.style.display = "none";
    angleSaveBtn.disabled = false;
  } catch (err) {
    showToast("Capture Failed", err.message, "error");
  }
});

angleSaveBtn.addEventListener("click", async () => {
  if (!pendingAnglePerson || !pendingAngleBlob) return;

  angleSaveBtn.disabled = true;
  try {
    await FaceAPI.addAngleFromFrame(pendingAnglePerson.id, pendingAngleBlob);
    showToast("Angle Added", `Saved a new face angle for '${pendingAnglePerson.name}'.`, "success");
    pendingAnglePerson = null;
    pendingAngleBlob = null;
    anglePanel.style.display = "none";
    await loadPersons();
  } catch (err) {
    showToast("Save Failed", err.message, "error");
    angleSaveBtn.disabled = false;
  }
});

angleCancelBtn.addEventListener("click", () => {
  pendingAnglePerson = null;
  pendingAngleBlob = null;
  anglePanel.style.display = "none";
});

function escapeHtml(str) {
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/'/g, "&#39;");
}

function formatDate(iso) {
  const d = new Date(iso);
  return d.toLocaleDateString() + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
