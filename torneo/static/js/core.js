/* Zona Cero — Utilidades base, CSRF, Toast y Temporizador de Sesión Admin (5 min en servidor) */

window.ZonaCero = (() => {
  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatCLP(amount) {
    const num = Number(amount || 0);
    return "$" + num.toLocaleString("es-CL") + " CLP";
  }

  function showToast(message, type = "info") {
    const area = document.getElementById("toast-area");
    if (!area) return;
    const div = document.createElement("div");
    div.className = `toast ${type}`;
    div.textContent = message;
    area.appendChild(div);
    setTimeout(() => div.remove(), 4200);
  }

  async function apiFetch(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = Object.assign({}, options.headers || {});
    if (method !== "GET" && method !== "HEAD") {
      headers["X-CSRFToken"] = getCsrfToken();
      if (options.body && !(options.body instanceof FormData)) {
        headers["Content-Type"] = "application/json";
      }
    }
    const resp = await fetch(url, {
      credentials: "same-origin",
      ...options,
      method,
      headers,
    });
    let data = {};
    try {
      data = await resp.json();
    } catch (_) {
      data = { ok: false, error: "Respuesta inválida del servidor." };
    }
    if (resp.status === 401 && data.session_expired) {
      showToast(data.error || "Sesión expirada.", "error");
      window.location.href = "/login/?expirada=1";
      throw new Error("SESSION_EXPIRED");
    }
    if (!resp.ok || data.ok === false) {
      throw new Error(data.error || "No se pudo completar la operación.");
    }
    return data;
  }

  // Temporizador de sesión de administrador (60 minutos, expiración estricta en servidor)
  function initAdminSessionTimer() {
    const pill = document.getElementById("admin-session-pill");
    const timerEl = document.getElementById("admin-session-timer");
    const extendBtn = document.getElementById("btn-extend-session");
    if (!pill || !timerEl) return;

    let remaining = parseInt(pill.dataset.remaining || "3600", 10);

    function render() {
      const mins = String(Math.floor(Math.max(0, remaining) / 60)).padStart(2, "0");
      const secs = String(Math.max(0, remaining) % 60).padStart(2, "0");
      timerEl.textContent = `${mins}:${secs}`;
      pill.classList.remove("warning", "danger");
      if (remaining <= 60) {
        pill.classList.add("danger");
      } else if (remaining <= 300) {
        pill.classList.add("warning");
      }
    }

    render();

    setInterval(() => {
      remaining -= 1;
      render();
      if (remaining <= 0) {
        window.location.href = "/login/?expirada=1";
      }
    }, 1000);

    // Sincronización periódica con el reloj real del servidor
    setInterval(async () => {
      try {
        const res = await apiFetch("/api/auth/session/status/");
        remaining = res.remaining_seconds;
        render();
      } catch (_) {}
    }, 30000);

    if (extendBtn) {
      extendBtn.addEventListener("click", async () => {
        try {
          const res = await apiFetch("/api/auth/session/extend/", { method: "POST" });
          remaining = res.remaining_seconds;
          render();
          showToast("Sesión extendida por 60 minutos.", "success");
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
  }

  function drawBracketConnectors(stageEl) {
    if (!stageEl) return;
    const svg = stageEl.querySelector(".bracket-svg-layer");
    if (!svg) return;

    const stageRect = stageEl.getBoundingClientRect();
    const width = Math.max(stageEl.scrollWidth, stageRect.width);
    const height = Math.max(stageEl.scrollHeight, stageRect.height);
    svg.setAttribute("width", String(width));
    svg.setAttribute("height", String(height));
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    const cards = Array.from(stageEl.querySelectorAll("[data-bracket-id]"));
    const byId = new Map();
    cards.forEach((el) => byId.set(String(el.dataset.bracketId), el));

    let paths = "";
    cards.forEach((src) => {
      const nextId = src.dataset.nextId;
      if (!nextId) return;
      const dst = byId.get(String(nextId));
      if (!dst) return;

      const r1 = src.getBoundingClientRect();
      const r2 = dst.getBoundingClientRect();
      const x1 = r1.right - stageRect.left;
      const y1 = r1.top - stageRect.top + r1.height / 2;
      const x2 = r2.left - stageRect.left;
      const y2 = r2.top - stageRect.top + r2.height / 2;
      const midX = x1 + (x2 - x1) * 0.5;
      const done = src.classList.contains("winner-done");

      paths += `<path d="M ${x1.toFixed(1)} ${y1.toFixed(1)} H ${midX.toFixed(1)} V ${y2.toFixed(1)} H ${x2.toFixed(1)}" class="bracket-line ${done ? "bracket-line-done" : ""}" />`;
      paths += `<circle cx="${x1.toFixed(1)}" cy="${y1.toFixed(1)}" r="3" class="bracket-dot ${done ? "bracket-dot-done" : ""}" />`;
      paths += `<circle cx="${x2.toFixed(1)}" cy="${y2.toFixed(1)}" r="3" class="bracket-dot ${done ? "bracket-dot-done" : ""}" />`;
    });

    svg.innerHTML = paths;
  }

  window.addEventListener("orientationchange", () => {
    setTimeout(() => {
      document.querySelectorAll(".bracket-stage").forEach((st) => drawBracketConnectors(st));
    }, 200);
  });

  document.addEventListener("DOMContentLoaded", initAdminSessionTimer);

  return {
    apiFetch,
    drawBracketConnectors,
    escapeHtml,
    formatCLP,
    showToast,
  };
})();
