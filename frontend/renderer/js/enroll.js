/** enroll.js — enrollment page logic */

const enrollNameInput  = document.getElementById("enroll-name");
const enrollBtn        = document.getElementById("btn-enroll");
const enrollMessage    = document.getElementById("enroll-message");
const sourceCamera     = document.getElementById("source-camera");
const sourceUpload     = document.getElementById("source-upload");
const uploadSection    = document.getElementById("upload-section");
const enrollFileInput  = document.getElementById("enroll-file");

// Enable enroll button when name is filled
enrollNameInput.addEventListener("input", () => {
  enrollBtn.disabled = enrollNameInput.value.trim().length < 2;
});

// Toggle upload section
[sourceCamera, sourceUpload].forEach((radio) => {
  radio.addEventListener("change", () => {
    uploadSection.style.display = sourceUpload.checked ? "block" : "none";
  });
});

enrollBtn.addEventListener("click", async () => {
  const name = enrollNameInput.value.trim();
  if (!name) return;

  enrollBtn.disabled = true;
  enrollBtn.innerHTML = '<div class="spinner"></div> Enrolling…';
  enrollMessage.textContent = "";

  try {
    let result;
    if (sourceUpload.checked) {
      const file = enrollFileInput.files[0];
      if (!file) throw new Error("Please select an image file.");
      result = await FaceAPI.enrollFromFile(name, file);
    } else {
      const frame = await window.captureCurrentCameraFrameBlob?.();
      if (!frame) throw new Error("No camera frame available.");
      result = await FaceAPI.enrollFromFrame(name, frame);
    }

    showToast("Enrolled ✓", `'${result.name}' added to gallery.`, "success");
    enrollMessage.textContent = result.message;
    enrollNameInput.value = "";
    enrollBtn.disabled = true;

    // Refresh gallery count
    window.refreshGalleryCount?.();
  } catch (err) {
    showToast("Enrollment Failed", err.message, "error");
    enrollMessage.textContent = `Error: ${err.message}`;
  } finally {
    enrollBtn.innerHTML = "✓ Enroll Person";
    enrollBtn.disabled = enrollNameInput.value.trim().length < 2;
  }
});
