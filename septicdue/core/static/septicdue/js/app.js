/* Septicdue: small progressive enhancements. Every page works without JavaScript. */
(() => {
  "use strict";

  // Service worker: offline shell for the provider portal.
  const swUrl = document.body && document.body.dataset.sw;
  if ("serviceWorker" in navigator && swUrl && window.isSecureContext) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register(swUrl, { scope: "/" }).catch(() => {});
    });
  }

  // Signing in on a shared phone: forget pages cached for the previous user.
  if (document.body && document.body.classList.contains("clear-cache") && "caches" in window) {
    caches.keys().then((keys) =>
      keys.forEach((key) =>
        caches.open(key).then((cache) =>
          cache.keys().then((requests) =>
            requests
              .filter((r) => new URL(r.url).pathname.startsWith("/provider/"))
              .forEach((r) => cache.delete(r)),
          ),
        ),
      ),
    );
  }

  // Online / offline indicator.
  const setOnline = () => document.body.classList.toggle("is-offline", !navigator.onLine);
  window.addEventListener("online", setOnline);
  window.addEventListener("offline", setOnline);
  document.addEventListener("DOMContentLoaded", setOnline);

  document.addEventListener("DOMContentLoaded", () => {
    // Copy-to-clipboard buttons.
    document.querySelectorAll("[data-copy]").forEach((button) => {
      button.addEventListener("click", async () => {
        const source = button.parentElement.querySelector("[data-copy-source]");
        if (!source) return;
        try {
          await navigator.clipboard.writeText(source.value);
        } catch {
          source.select();
          document.execCommand("copy");
        }
        const label = button.textContent;
        button.textContent = "Copied";
        setTimeout(() => (button.textContent = label), 1500);
      });
    });

    // Chart tooltips: hover or keyboard focus on a bar.
    document.querySelectorAll("[data-chart]").forEach((box) => {
      const tip = document.createElement("div");
      tip.className = "chart-tip is-hidden";
      tip.setAttribute("role", "tooltip");
      box.appendChild(tip);
      const svg = box.querySelector("svg");
      const show = (group) => {
        const vb = svg.viewBox.baseVal;
        const scale = svg.getBoundingClientRect().width / vb.width;
        tip.textContent = group.dataset.tip;
        tip.style.left = `${parseFloat(group.dataset.x) * scale}px`;
        tip.style.top = `${parseFloat(group.dataset.y) * scale}px`;
        tip.classList.remove("is-hidden");
      };
      const hide = () => tip.classList.add("is-hidden");
      box.querySelectorAll(".bar-group").forEach((group) => {
        group.addEventListener("mouseenter", () => show(group));
        group.addEventListener("focus", () => show(group));
        group.addEventListener("mouseleave", hide);
        group.addEventListener("blur", hide);
      });
    });

    // Overdue queue: select all, and a live count on the button.
    const queueForm = document.querySelector("[data-queue-form]");
    if (queueForm) {
      const boxes = [...queueForm.querySelectorAll("[data-row-check]:not(:disabled)")];
      const all = queueForm.querySelector("[data-select-all]");
      const button = queueForm.querySelector("[data-write-button]");
      const label = queueForm.querySelector("[data-write-label]");
      const original = label ? label.textContent : "";
      const sync = () => {
        const n = boxes.filter((b) => b.checked).length;
        if (!label) return;
        if (n) {
          label.textContent = `Write ${n} selected letter${n === 1 ? "" : "s"}`;
          button.disabled = false;
        } else {
          label.textContent = original;
          button.disabled = /Write 0 /.test(original);
        }
      };
      if (all) {
        all.addEventListener("change", () => {
          boxes.forEach((b) => (b.checked = all.checked));
          sync();
        });
      }
      boxes.forEach((b) => b.addEventListener("change", sync));
    }
  });
})();
