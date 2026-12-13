// This page is always opened with a full navigation. Never cache the bearer in markup or storage.
(() => {
  const form = document.getElementById("agent-issue");
  const key = document.getElementById("agent-key");
  const reveal = document.getElementById("agent-reveal");
  const error = document.getElementById("agent-error");
  if (!form || !key || !reveal || !error) return;
  document.getElementById("agent-endpoint").value = new URL("/mcp/admin", location.origin).href;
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
