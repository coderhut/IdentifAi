/** events.js - Phase 3 evidence browser */

const eventsGrid = document.getElementById("events-grid");

async function loadEvents() {
  eventsGrid.innerHTML = `<div class="empty-state"><p>Loading...</p></div>`;
  try {
    const events = await FaceAPI.getEvents(200);
    renderEvents(events);
  } catch (err) {
    showToast("Events Error", err.message, "error");
  }
}

function renderEvents(events) {
  if (!events.length) {
    eventsGrid.innerHTML = `
      <div class="empty-state">
        <h3>No events yet</h3>
        <p>RTSP sources and video jobs will save evidence snapshots here.</p>
      </div>`;
    return;
  }

  eventsGrid.innerHTML = events
    .map((event) => {
      const label = event.person_id ? escapeHtml(event.person_name ?? "Known") : "Unknown";
      const badge = event.person_id ? "badge-success" : "badge-unknown";
      const image = event.has_face_crop
        ? `<img src="${FaceAPI.getEventImageUrl(event.id, "face")}" alt="${label}" />`
        : `<div class="source-snapshot-placeholder">No image</div>`;
      return `
        <div class="event-card">
          <div class="event-image">${image}</div>
          <div class="event-body">
            <span class="badge ${badge}">${label}</span>
            <div class="event-meta">${event.confidence ? `${(event.confidence * 100).toFixed(0)}%` : "-"}</div>
            <div class="event-meta">${escapeHtml(event.camera_id ?? "-")}</div>
            <div class="event-meta">${formatDate(event.created_at)}</div>
          </div>
        </div>`;
    })
    .join("");
}

window.loadEvents = loadEvents;
document.getElementById("btn-refresh-events").addEventListener("click", loadEvents);
