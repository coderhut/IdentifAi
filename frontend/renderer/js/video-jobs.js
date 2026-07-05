/** video-jobs.js - recorded video processing */

const videoJobsTbody = document.getElementById("video-jobs-tbody");
const videoFileInput = document.getElementById("video-file");
const videoFpsInput = document.getElementById("video-fps");

async function loadVideoJobs() {
  videoJobsTbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">Loading...</td></tr>`;
  try {
    const jobs = await FaceAPI.getVideoJobs();
    renderVideoJobs(jobs);
  } catch (err) {
    showToast("Video Jobs Error", err.message, "error");
  }
}

function renderVideoJobs(jobs) {
  if (!jobs.length) {
    videoJobsTbody.innerHTML = `
      <tr><td colspan="7">
        <div class="empty-state">
          <h3>No video jobs yet</h3>
          <p>Upload a recorded video file to process detections.</p>
        </div>
      </td></tr>`;
    return;
  }

  videoJobsTbody.innerHTML = jobs
    .map((job) => {
      const statusClass = job.status === "completed" ? "badge-success" : job.status === "error" ? "badge-danger" : "badge-warning";
      const canCancel = job.status === "queued" || job.status === "running";
      return `
        <tr>
          <td>${job.id}</td>
          <td><span class="badge ${statusClass}">${escapeHtml(job.status)}</span></td>
          <td>
            <div class="progress-wrap">
              <div class="progress-fill" style="width:${Math.max(0, Math.min(100, job.progress || 0))}%"></div>
            </div>
            <span style="font-size:11px; color:var(--text-muted);">${Number(job.progress || 0).toFixed(1)}%</span>
          </td>
          <td>${job.processed_frames}${job.frame_count ? ` / ${job.frame_count}` : ""}</td>
          <td>${job.detections_count}</td>
          <td style="color:var(--text-muted); font-size:12px;">${formatDate(job.started_at)}</td>
          <td>
            <div class="table-actions">
              ${canCancel ? `<button class="btn btn-secondary btn-sm" data-job-cancel="${job.id}">Cancel</button>` : ""}
              <button class="btn btn-secondary btn-sm" data-job-events="${job.id}">Events</button>
            </div>
          </td>
        </tr>`;
    })
    .join("");
}

async function uploadVideoJob() {
  const file = videoFileInput.files?.[0];
  if (!file) {
    showToast("Missing Video", "Choose a video file first.", "error");
    return;
  }
  try {
    await FaceAPI.uploadVideoJob(file, Number(videoFpsInput.value || 2), true);
    videoFileInput.value = "";
    showToast("Video Job Started", "The backend is processing the video.", "info");
    await loadVideoJobs();
  } catch (err) {
    showToast("Upload Failed", err.message, "error");
  }
}

videoJobsTbody.addEventListener("click", async (event) => {
  const cancelId = event.target.dataset.jobCancel;
  const eventsId = event.target.dataset.jobEvents;
  try {
    if (cancelId) {
      await FaceAPI.cancelVideoJob(cancelId);
      await loadVideoJobs();
    }
    if (eventsId) {
      navigateTo("events");
      await window.loadEvents?.();
    }
  } catch (err) {
    showToast("Video Job Action Failed", err.message, "error");
  }
});

window.loadVideoJobs = loadVideoJobs;
document.getElementById("btn-refresh-video-jobs").addEventListener("click", loadVideoJobs);
document.getElementById("btn-upload-video-job").addEventListener("click", uploadVideoJob);
