/** nav.js — sidebar page navigation */

const pages = ["live-feed", "alerts", "enroll", "persons", "unknowns", "logs", "alert-log"];

function navigateTo(pageId) {
  pages.forEach((id) => {
    document.getElementById(`page-${id}`)?.classList.toggle("active", id === pageId);
    document.querySelector(`[data-page="${id}"]`)?.classList.toggle("active", id === pageId);
  });

  // Trigger page-specific load hooks
  if (pageId === "persons") window.loadPersons?.();
  if (pageId === "alerts") window.loadAlerts?.();
  if (pageId === "unknowns") window.loadUnknowns?.();
  if (pageId === "logs") window.loadLogs?.();
  if (pageId === "alert-log") window.loadAlertLog?.();
}

document.querySelectorAll(".nav-item[data-page]").forEach((btn) => {
  btn.addEventListener("click", () => navigateTo(btn.dataset.page));
});
