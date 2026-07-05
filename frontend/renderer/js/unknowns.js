/** unknowns.js - review and enroll unknown face captures */

const unknownsGrid = document.getElementById("unknowns-grid");

async function loadUnknowns() {
  unknownsGrid.innerHTML = `<div class="empty-state"><span class="empty-icon">?</span><p>Loading...</p></div>`;
  try {
    const unknowns = await FaceAPI.getUnknowns();
    if (unknowns.length === 0) {
      unknownsGrid.innerHTML = `
        <div class="empty-state">
          <span class="empty-icon">?</span>
          <h3>No unknown faces saved</h3>
          <p>Novel unknown detections will appear here for review.</p>
        </div>`;
      return;
    }

    unknownsGrid.innerHTML = unknowns
      .map(
        (id) => `
      <div class="unknown-card" data-unknown-id="${id}">
        <img src="${FaceAPI.getUnknownImageUrl(id)}" alt="Unknown face" />
        <input class="input" id="unknown-name-${id}" placeholder="Name this person" />
        <div class="unknown-actions">
          <button class="btn btn-primary btn-sm" onclick="enrollUnknown('${id}')">Enroll</button>
          <button class="btn btn-danger btn-sm" onclick="discardUnknown('${id}')">Discard</button>
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    showToast("Unknowns Failed", err.message, "error");
  }
}

window.loadUnknowns = loadUnknowns;

window.enrollUnknown = async (id) => {
  const input = document.getElementById(`unknown-name-${id}`);
  const name = input?.value.trim();
  if (!name) {
    showToast("Name Required", "Enter a name before enrolling.", "error");
    return;
  }

  try {
    const result = await FaceAPI.enrollUnknown(id, name);
    showToast("Unknown Enrolled", `'${result.name}' added to gallery.`, "success");
    await loadUnknowns();
    window.refreshGalleryCount?.();
  } catch (err) {
    showToast("Enroll Failed", err.message, "error");
  }
};

window.discardUnknown = async (id) => {
  try {
    await FaceAPI.discardUnknown(id);
    showToast("Discarded", "Unknown capture removed.", "info");
    await loadUnknowns();
  } catch (err) {
    showToast("Discard Failed", err.message, "error");
  }
};

document.getElementById("btn-refresh-unknowns").addEventListener("click", loadUnknowns);
