/* Registration page: camera preview and capture request (no images uploaded). */
(function () {
  "use strict";

  const form = document.getElementById("register-form");
  const feed = document.getElementById("feed");
  const placeholder = document.getElementById("camera-placeholder");
  const camPill = document.getElementById("cam-pill");
  const button = document.getElementById("btn-capture");
  const progress = document.getElementById("capture-progress");
  const progressText = document.getElementById("progress-text");
  const errorBox = document.getElementById("form-error");
  const success = document.getElementById("success-panel");
  const successTitle = document.getElementById("success-title");
  const successBody = document.getElementById("success-body");
  const another = document.getElementById("btn-another");

  let clock = null;

  async function startCamera() {
    camPill.textContent = "starting…";
    camPill.className = "pill pill-off";
    try {
      const data = await window.api("/api/camera/start", { method: "POST" });
      if (!data.ok) throw new Error(data.error || "Camera unavailable.");
      feed.src = "/video_feed?t=" + Date.now();
      placeholder.style.display = "none";
      camPill.textContent = "Live";
      camPill.className = "pill pill-live";
    } catch (err) {
      camPill.textContent = "camera error";
      camPill.className = "pill pill-error";
      window.toast(err.message, "error");
    }
  }

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function setBusy(busy) {
    button.disabled = busy;
    form.querySelectorAll("input").forEach(function (input) { input.disabled = busy; });
    progress.hidden = !busy;
    document.getElementById("consent").disabled = busy;
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    errorBox.hidden = true;
    success.hidden = true;

    if (!form.reportValidity()) return;
    if (!document.getElementById("consent").checked) {
      showError("You must give consent before face data can be captured.");
      return;
    }

    setBusy(true);
    const started = Date.now();
    clock = setInterval(function () {
      const seconds = Math.floor((Date.now() - started) / 1000);
      progressText.textContent = "Capturing face encodings… " + seconds + "s. Hold still and look at the camera.";
    }, 300);

    const payload = {
      name: document.getElementById("name").value.trim(),
      employee_id: document.getElementById("employee_id").value.trim(),
      department: document.getElementById("department").value.trim(),
      consent: true,
    };

    try {
      const data = await window.api("/api/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      success.hidden = false;
      successTitle.textContent = data.name + " registered";
      successBody.textContent = data.message;
      window.toast(data.message, "success");
      form.reset();
      document.getElementById("name").focus();
    } catch (err) {
      showError(err.message);
      window.toast(err.message, "error");
    } finally {
      clearInterval(clock);
      clock = null;
      setBusy(false);
    }
  });

  another.addEventListener("click", function () {
    success.hidden = true;
    document.getElementById("name").focus();
  });

  startCamera();
})();
