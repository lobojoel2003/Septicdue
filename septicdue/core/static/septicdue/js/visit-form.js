/* Visit form: live permit-limit checks, phone photo downscaling, offline-safe submit. */
(() => {
  "use strict";

  const MAX_EDGE = 2048;
  const QUALITY = 0.85;

  function checkLab(row) {
    const input = row.querySelector("input");
    const out = row.querySelector("[data-lab-check]");
    row.classList.remove("is-ok", "is-high", "is-low");
    if (!input || input.value.trim() === "") {
      out.textContent = "";
      return;
    }
    const value = Number(input.value);
    if (Number.isNaN(value)) return;
    const max = input.dataset.max !== undefined ? Number(input.dataset.max) : null;
    const min = input.dataset.min !== undefined ? Number(input.dataset.min) : null;
    const unit = input.dataset.unit || "";
    if (max !== null && value > max) {
      row.classList.add("is-high");
      out.textContent = `⚠ Above the permit limit of ${max} ${unit}`;
    } else if (min !== null && value < min) {
      row.classList.add("is-low");
      out.textContent = `⚠ Below the permit minimum of ${min} ${unit}`;
    } else {
      row.classList.add("is-ok");
      out.textContent = `✓ Within limit (${input.dataset.limitLabel})`;
    }
  }

  function syncSections(form) {
    form.querySelectorAll("[data-show-when]").forEach((section) => {
      const box = form.querySelector(`input[name="${section.dataset.showWhen}"]`);
      section.classList.toggle("is-hidden", !(box && box.checked));
    });
  }

  async function downscale(file) {
    if (!file.type.startsWith("image/") || !window.createImageBitmap) return file;
    try {
      const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
      const scale = Math.min(1, MAX_EDGE / Math.max(bitmap.width, bitmap.height));
      if (scale === 1 && file.size < 1.5 * 1024 * 1024) return file;
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(bitmap.width * scale);
      canvas.height = Math.round(bitmap.height * scale);
      canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", QUALITY));
      if (!blob) return file;
      const name = file.name.replace(/\.[^.]+$/, "") + ".jpg";
      return new File([blob], name, { type: "image/jpeg" });
    } catch {
      return file;
    }
  }

  function showErrors(form, errors) {
    const box = form.querySelector("[data-form-errors]");
    form.querySelectorAll(".error.js").forEach((el) => el.remove());
    const general = [];
    for (const [field, messages] of Object.entries(errors)) {
      const input = form.querySelector(`[name="${field}"]`);
      if (input && field !== "__all__") {
        const p = document.createElement("p");
        p.className = "error js";
        p.textContent = messages.join(" ");
        (input.closest(".field, .lab-row, fieldset") || input.parentElement).appendChild(p);
      } else {
        general.push(...messages);
      }
    }
    box.textContent = general.length ? general.join(" ") : "Please fix the highlighted fields.";
    box.classList.remove("is-hidden");
    box.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function newRef() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("[data-visit-form]");
    if (!form) return;
    // One key per report: retries and double taps are saved once on the server.
    const ref = form.querySelector("[data-client-ref]");
    if (ref && !ref.value) ref.value = newRef();

    form.querySelectorAll("[data-lab-row]").forEach((row) => {
      row.querySelector("input")?.addEventListener("input", () => checkLab(row));
      checkLab(row);
    });
    form.querySelectorAll('input[type="checkbox"]').forEach((box) =>
      box.addEventListener("change", () => syncSections(form)),
    );
    syncSections(form);

    // Photo previews (and downscaled copies ready for upload).
    const fileInput = form.querySelector('input[type="file"]');
    const previews = form.querySelector("[data-photo-previews]");
    let photos = [];
    fileInput?.addEventListener("change", async () => {
      const picked = [...fileInput.files];
      const scaled = await Promise.all(picked.map(downscale));
      photos = photos.concat(scaled);
      previews.replaceChildren(
        ...photos.map((file) => {
          const img = document.createElement("img");
          img.alt = file.name;
          img.src = URL.createObjectURL(file);
          return img;
        }),
      );
      fileInput.value = "";
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector("[data-submit]");
      button.disabled = true;
      const data = new FormData(form);
      data.delete("photos");
      photos.forEach((file) => data.append("photos", file, file.name));
      const outbox = window.SepticdueOutbox;
      const label = `${form.dataset.systemLabel} · ${data.get("visit_date") || ""}`;

      const saveOffline = async () => {
        await outbox.add({ url: form.action || location.href, entries: outbox.serialize(data), label });
        location.href = "/provider/?saved=offline";
      };

      if (!navigator.onLine && outbox) {
        await saveOffline();
        return;
      }
      try {
        const { status, payload } = await outbox.send(form.action || location.href, data);
        if (payload.ok) {
          location.href = payload.redirect;
        } else if (status === 400) {
          showErrors(form, payload.errors || {});
          button.disabled = false;
        }
      } catch (err) {
        if (err.retry) {
          showErrors(form, { __all__: [err.message] });
          button.disabled = false;
        } else if (outbox) {
          await saveOffline(); // network dropped mid-submit
        }
      }
    });
  });
})();
