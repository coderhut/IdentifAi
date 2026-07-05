/**
 * app.js
 * App-wide initialization and shared state.
 */

async function refreshGalleryCount() {
  try {
    const persons = await FaceAPI.getPersons();
    document.getElementById("gallery-count").textContent = persons.length;
  } catch (_) {
    document.getElementById("gallery-count").textContent = "-";
  }
}

window.refreshGalleryCount = refreshGalleryCount;

(async () => {
  await refreshGalleryCount();
})();
