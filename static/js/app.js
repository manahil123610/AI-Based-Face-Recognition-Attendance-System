/* Shared helpers: CSRF fetch wrapper, flash dismissal, toasts, confirms. */
(function () {
  "use strict";

  const meta = document.querySelector('meta[name="csrf-token"]');
  window.CSRF_TOKEN = meta ? meta.content : "";

  window.api = async function (url, options) {
    const opts = Object.assign({ method: "GET", headers: {} }, options || {});
    opts.headers = Object.assign({}, opts.headers);
    if (opts.body && !(opts.body instanceof FormData)) {
      opts.headers["Content-Type"] = "application/json";
    }
    if (opts.method !== "GET") {
      opts.headers["X-CSRF-Token"] = window.CSRF_TOKEN;
    }
    const res = await fetch(url, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { /* non-JSON */ }
    if (!res.ok) {
      const message = (data && (data.error || data.message)) || ("Request failed (" + res.status + ")");
      throw new Error(message);
    }
    return data;
  };

  document.querySelectorAll(".flash").forEach(function (el) {
    setTimeout(function () {
      el.style.transition = "opacity .4s ease";
      el.style.opacity = "0";
      setTimeout(function () { el.remove(); }, 450);
    }, 6000);
  });

  window.toast = function (message, kind) {
    let stack = document.querySelector(".toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.className = "toast-stack";
      document.body.appendChild(stack);
    }
    const el = document.createElement("div");
    el.className = "toast toast-" + (kind || "info");
    el.textContent = message;
    stack.appendChild(el);
    setTimeout(function () {
      el.style.opacity = "0";
      setTimeout(function () { el.remove(); }, 350);
    }, 4200);
  };

  window.confirmSubmit = function (message) {
    return window.confirm(message);
  };
})();
