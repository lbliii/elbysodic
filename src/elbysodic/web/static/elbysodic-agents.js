// This page is always opened with a full navigation. Never cache the bearer in markup or storage.
(() => {
  const form = document.getElementById("agent-issue");
  const key = document.getElementById("agent-key");
  const reveal = document.getElementById("agent-reveal");
  const error = document.getElementById("agent-error");
  if (!form || !key || !reveal || !error) return;
  // Provider windows are cross-origin. Only show success when Studio returns a new grant.
  const notice = document.getElementById("agent-return");
  const connections = document.getElementById("agent-connections");
  let pending = "";
  let checking = false;
  document.querySelectorAll("[data-agent-launch]").forEach(link => {
    link.addEventListener("click", () => {
      pending = link.dataset.agentLaunch;
      notice.hidden = false;
      notice.textContent = pending === "claude"
        ? "In Claude, choose Add, then Connect. If you had to sign in first, reopen the link."
        : "Finish connecting Elbysodic in ChatGPT, then return here.";
    });
  });
  async function checkConnections() {
    if (!pending || checking || document.hidden || !connections || !reveal.hidden) return;
    checking = true;
    try {
      const response = await fetch(location.pathname, {
        cache: "no-store", mode: "same-origin", redirect: "error"
      });
      if (!response.ok) throw new Error();
      const doc = new DOMParser().parseFromString(await response.text(), "text/html");
      const next = doc.getElementById("agent-connections");
      if (!next || !connections.dataset.owner || next.dataset.owner !== connections.dataset.owner) throw new Error();
      const oldIds = new Set(Array.from(connections.querySelectorAll("[data-grant]"), row => row.dataset.grant));
      const added = Array.from(next.querySelectorAll("[data-grant]")).some(row => !oldIds.has(row.dataset.grant));
      if (added) {
        pending = "";
        if (button.disabled || document.getElementById("agent-name").value || !reveal.hidden) {
          notice.textContent = "New connection saved. Reload after finishing your key setup.";
        } else {
          location.reload();
        }
      } else {
        notice.textContent = "No new connection here yet. Finish setup in your assistant or check the realm you chose.";
      }
    } catch {
      notice.textContent = "Couldn’t check connections. Reload Studio to try again.";
    } finally {
      checking = false;
    }
  }
  window.addEventListener("focus", checkConnections);
  document.addEventListener("visibilitychange", checkConnections);
  const button = form.querySelector("button");
  button.disabled = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (button.disabled) return;
    button.disabled = true;
    error.textContent = "";
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: {Accept: "application/json"},
        body: new URLSearchParams(new FormData(form)),
        cache: "no-store",
        mode: "same-origin",
        redirect: "error",
      });
      const data = await response.json();
      if (!response.ok || !data.key) {
        error.textContent = data.error || "Reload this page and sign in again.";
        return;
      }
      form.hidden = true;
      key.value = data.key;
      reveal.hidden = false;
      key.focus();
      key.select();
    } catch {
      error.textContent = "Couldn’t display your key. Reload and revoke any unseen key before retrying.";
    } finally {
      button.disabled = form.hidden;
    }
  });
  window.addEventListener("pagehide", () => {
    key.value = "";
    reveal.hidden = true;
  });
  window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload();
  });
})();
