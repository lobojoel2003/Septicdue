/* Offline outbox: reports submitted without signal are kept in IndexedDB
   and sent automatically when the phone is back online. */
(() => {
  "use strict";

  const DB_NAME = "septicdue";
  const STORE = "outbox";

  function openDb() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, 1);
      request.onupgradeneeded = () => {
        request.result.createObjectStore(STORE, { keyPath: "id", autoIncrement: true });
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  async function tx(mode, fn) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const t = db.transaction(STORE, mode);
      const result = fn(t.objectStore(STORE));
      t.oncomplete = () => resolve(result && "result" in result ? result.result : undefined);
      t.onerror = () => reject(t.error);
    });
  }

  function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  // FormData can't go into IndexedDB directly; store plain entries (Blobs are fine).
  function serialize(formData) {
    const entries = [];
    for (const [key, value] of formData.entries()) {
      if (key === "csrfmiddlewaretoken") continue;
      entries.push([key, value]);
    }
    return entries;
  }

  function deserialize(entries) {
    const data = new FormData();
    for (const [key, value] of entries) {
      if (value instanceof Blob) data.append(key, value, value.name || "photo.jpg");
      else data.append(key, value);
    }
    return data;
  }

  async function send(url, formData) {
    const response = await fetch(url, {
      method: "POST",
      body: formData,
      credentials: "same-origin",
      headers: { "X-Septicdue-Async": "1", "X-CSRFToken": csrfToken(), Accept: "application/json" },
    });
    const type = response.headers.get("content-type") || "";
    if (!type.includes("application/json")) {
      const signedOut = response.status === 403 || response.url.includes("/accounts/login");
      const error = new Error(signedOut ? "Sign in again to send." : "Unexpected reply from the server.");
      error.retry = true;
      throw error;
    }
    const payload = await response.json();
    return { status: response.status, payload };
  }

  async function add(item) {
    await tx("readwrite", (store) => store.add({ ...item, savedAt: Date.now() }));
    await refresh();
  }

  async function all() {
    return (await tx("readonly", (store) => store.getAll())) || [];
  }

  async function remove(id) {
    await tx("readwrite", (store) => store.delete(id));
  }

  let flushing = false;
  async function flush() {
    if (flushing || !navigator.onLine) return;
    flushing = true;
    try {
      for (const item of await all()) {
        try {
          const { status, payload } = await send(item.url, deserialize(item.entries));
          if (payload.ok) {
            await remove(item.id);
          } else if (status === 400) {
            // The server rejected the data; keep it visible so the user can redo it.
            item.error = Object.values(payload.errors || {}).flat().join(" ");
            await tx("readwrite", (store) => store.put(item));
          }
        } catch (err) {
          if (!err.retry) break; // still offline
          item.error = err.message;
          await tx("readwrite", (store) => store.put(item));
        }
      }
    } finally {
      flushing = false;
      await refresh();
    }
  }

  async function refresh() {
    let items = [];
    try {
      items = await all();
    } catch {
      return;
    }
    const pill = document.querySelector("[data-outbox-pill]");
    const count = document.querySelector("[data-outbox-count]");
    if (pill && count) {
      count.textContent = String(items.length);
      pill.classList.toggle("show", items.length > 0);
    }
    const list = document.querySelector("[data-outbox-list]");
    const ul = document.querySelector("[data-outbox-items]");
    if (list && ul) {
      list.classList.toggle("is-hidden", items.length === 0);
      ul.replaceChildren(
        ...items.map((item) => {
          const li = document.createElement("li");
          const text = document.createElement("div");
          const strong = document.createElement("strong");
          strong.textContent = item.label || "Visit report";
          const small = document.createElement("div");
          small.className = "muted small";
          small.textContent = item.error
            ? `Not sent: ${item.error}`
            : `Saved ${new Date(item.savedAt).toLocaleString()}`;
          text.append(strong, small);
          const spacer = document.createElement("span");
          const remove = document.createElement("button");
          remove.type = "button";
          remove.className = "btn small";
          remove.textContent = "Discard";
          remove.addEventListener("click", async () => {
            if (confirm("Discard this unsent report?")) {
              await tx("readwrite", (store) => store.delete(item.id));
              refresh();
            }
          });
          li.append(spacer, text, remove);
          return li;
        }),
      );
    }
  }

  window.SepticdueOutbox = { add, flush, refresh, send, serialize };

  window.addEventListener("online", flush);
  document.addEventListener("DOMContentLoaded", () => {
    if (new URLSearchParams(location.search).get("saved") === "offline") {
      const note = document.createElement("ul");
      note.className = "flash";
      note.setAttribute("role", "status");
      const li = document.createElement("li");
      li.className = "warning";
      li.textContent = "No signal — the report is saved on this phone and will send automatically.";
      note.append(li);
      document.querySelector("#content")?.prepend(note);
    }
    refresh().then(flush);
    document.querySelector("[data-outbox-pill]")?.addEventListener("click", flush);
    document.querySelector("[data-outbox-flush]")?.addEventListener("click", flush);
  });
})();
