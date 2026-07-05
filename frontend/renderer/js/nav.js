/** nav.js — sidebar page navigation */

const pages = [
  "live-feed",
  "dashboard",
  "sources",
  "video-jobs",
  "events",
  "settings",
  "alerts",
  "enroll",
  "persons",
  "unknowns",
  "logs",
  "alert-log",
];

function navigateTo(pageId) {
  pages.forEach((id) => {
    document.getElementById(`page-${id}`)?.classList.toggle("active", id === pageId);
    document.querySelector(`[data-page="${id}"]`)?.classList.toggle("active", id === pageId);
  });

  // Trigger page-specific load hooks
  if (pageId === "persons") window.loadPersons?.();
  if (pageId === "dashboard") window.loadDashboard?.();
  if (pageId === "sources") window.loadSources?.();
  if (pageId === "video-jobs") window.loadVideoJobs?.();
  if (pageId === "events") window.loadEvents?.();
  if (pageId === "settings") window.loadSettings?.();
  if (pageId === "alerts") window.loadAlerts?.();
  if (pageId === "unknowns") window.loadUnknowns?.();
  if (pageId === "logs") window.loadLogs?.();
  if (pageId === "alert-log") window.loadAlertLog?.();
}

document.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
  btn.addEventListener("click", () => navigateTo(btn.dataset.page));
});
