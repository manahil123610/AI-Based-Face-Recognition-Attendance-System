/* Live recognition page: camera control, MJPEG feed, status polling, toasts. */
(function () {
  "use strict";

  const feed = document.getElementById("feed");
  const placeholder = document.getElementById("camera-placeholder");
  const badge = document.getElementById("live-badge");
  const pill = document.getElementById("state-pill");
  const hint = document.getElementById("camera-hint");
  const startBtn = document.getElementById("btn-start");
  const stopBtn = document.getElementById("btn-stop");
  const facesBox = document.getElementById("faces");
  const eventsBox = document.getElementById("events");
  const knownCount = document.getElementById("known-count");
  const clearLog = document.getElementById("clear-log");

  let running = false;
  let after = 0;
  let timer = null;
  let firstPoll = true;

  function applyState(on) {
    if (running === on && feed.getAttribute("src")) return;
    running = on;
    pill.textContent = on ? "Live" : "Camera off";
    pill.className = "pill " + (on ? "pill-live" : "pill-off");
    badge.textContent = on ? "LIVE" : "OFFLINE";
    badge.classList.toggle("on", on);
    placeholder.style.display = on ? "none" : "flex";
    startBtn.disabled = on;
    stopBtn.disabled = !on;
    if (on) {
      if (!feed.getAttribute("src")) feed.src = "/video_feed?t=" + Date.now();
    } else {
      feed.removeAttribute("src");
    }
  }

  async function start() {
    startBtn.disabled = true;
    hint.textContent = "Starting camera…";
    try {
      const data = await window.api("/api/camera/start", { method: "POST" });
      if (!data.ok) throw new Error(data.error || "Camera unavailable.");
      applyState(true);
      feed.src = "/video_feed?t=" + Date.now();
      hint.textContent = "Blink naturally once your name appears to confirm liveness.";
      if (!timer) timer = setInterval(poll, 1200);
    } catch (err) {
      window.toast(err.message, "error");
      hint.textContent = err.message;
      applyState(false);
    }
  }

  async function stop() {
    try {
      await window.api("/api/camera/stop", { method: "POST" });
    } catch (err) {
      window.toast(err.message, "error");
    }
    applyState(false);
    if (timer) { clearInterval(timer); timer = null; }
    facesBox.innerHTML = '<p class="muted small">No face in frame.</p>';
    hint.textContent = "Camera stopped.";
  }

  function faceRow(face) {
    const row = document.createElement("div");
    row.className = "face-row";
    const dot = document.createElement("span");
    dot.className = "face-dot " + (face.known ? (face.blink ? "ok" : "wait") : "danger");
    const body = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = face.name;
    const meta = document.createElement("span");
    if (!face.known) {
      meta.textContent = "Unknown — not logged";
    } else {
      const bits = [(face.confidence || 0).toFixed(1) + "% confidence"];
      bits.push(face.blink ? "blink detected" : "blink to confirm");
      if (face.ear !== null && face.ear !== undefined) bits.push("EAR " + face.ear);
      meta.textContent = bits.join(" · ");
    }
    body.appendChild(name);
    body.appendChild(meta);
    row.appendChild(dot);
    row.appendChild(body);
    return row;
  }

  function renderFaces(faces) {
    facesBox.innerHTML = "";
    if (!faces.length) {
      facesBox.innerHTML = '<p class="muted small">No face in frame.</p>';
      return;
    }
    faces.forEach(function (face) { facesBox.appendChild(faceRow(face)); });
  }

  function addEvent(event, notify) {
    const empty = eventsBox.querySelector(".muted");
    if (empty) empty.remove();
    const item = document.createElement("div");
    item.className = "event-item event-" + event.type;
    const time = document.createElement("span");
    time.className = "event-time";
    time.textContent = event.at;
    const text = document.createElement("span");
    text.textContent = event.message;
    item.appendChild(time);
    item.appendChild(text);
    eventsBox.prepend(item);
    while (eventsBox.children.length > 40) eventsBox.removeChild(eventsBox.lastChild);
    if (notify) {
      const kind = { present: "success", already: "warning", unknown: "error", error: "error" }[event.type] || "info";
      window.toast(event.message, kind);
    }
  }

  async function poll() {
    try {
      const data = await window.api("/api/live/status?after=" + after);
      if (data.error && !data.running) hint.textContent = data.error;
      applyState(data.running);
      if (!data.running && timer) {
        clearInterval(timer); timer = null;
      }
      knownCount.textContent = data.known_encodings + " encodings";
      renderFaces(data.faces || []);
      if (firstPoll) {
        // Start from "now": do not replay the backlog as a wall of toasts.
        after = data.next_event || 0;
        firstPoll = false;
        return;
      }
      (data.events || []).forEach(function (event) {
        after = Math.max(after, event.id);
        addEvent(event, true);
      });
    } catch (err) {
      /* transient failures are ignored; next poll retries */
    }
  }

  startBtn.addEventListener("click", start);
  stopBtn.addEventListener("click", stop);
  clearLog.addEventListener("click", function () {
    eventsBox.innerHTML = '<p class="muted small">Log cleared.</p>';
  });

  applyState(false);
  start();
})();
