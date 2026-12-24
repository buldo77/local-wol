"use strict";
const csrf = document.querySelector("meta[name=csrf]").content;

const https = document.getElementById("needs-https");
if (https && location.protocol !== "https:") https.hidden = false;

const current = document.querySelector("nav [aria-current]");
if (current) current.parentElement.scrollLeft = current.offsetLeft - 16;

// Field help: the "?" button shows or hides the explanation under the field.
document.addEventListener("click", (event) => {
  const button = event.target.closest(".tip");
  if (!button) return;
  const open = button.getAttribute("aria-expanded") !== "true";
  button.setAttribute("aria-expanded", String(open));
  document.getElementById(button.getAttribute("aria-controls")).hidden = !open;
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  for (const button of document.querySelectorAll('.tip[aria-expanded="true"]')) {
    button.setAttribute("aria-expanded", "false");
    document.getElementById(button.getAttribute("aria-controls")).hidden = true;
  }
});

document.addEventListener("submit", (event) => {
  const text = event.target.dataset.confirm;
  if (text && !confirm(text)) event.preventDefault();
});

// Fields that only matter for some values of a radio, checkbox or select: "name=value|value".
for (const field of document.querySelectorAll("[data-when]")) {
  const [name, wanted] = field.dataset.when.split("=");
  const values = wanted.split("|");
  const controls = document.querySelectorAll(`input[name="${name}"], select[name="${name}"]`);
  const update = () => {
    field.hidden = ![...controls].some((c) => (c.checked || c.tagName === "SELECT") && values.includes(c.value));
  };
  controls.forEach((c) => c.addEventListener("change", update));
  update();
}

const list = document.getElementById("hosts");
if (list) {
  const headers = { Accept: "application/json", "X-CSRF-Token": csrf };
  const seen = {}; // last wake id known when the page opened: older results are history
  const texts = JSON.parse(list.dataset.texts);
  let first = true, timer, latest = 0, failures = 0;

  const describe = (host, checked) => {
    const wake = host.wake;
    if (wake && wake.outcome === "pending") return ["waking", texts.waking.replace("{seconds}", wake.seconds), ""];
    const fresh = wake && wake.id !== seen.id;
    if (host.online) return ["on", fresh && wake.outcome === "ok" ? wake.detail : texts.on, "good"];
    if (host.error) return ["", host.error, "bad"];
    if (fresh && wake.outcome === "ko") return ["", wake.detail, "bad"];
    if (fresh && wake.outcome === "sent") return ["", texts.sent, ""];
    return ["", checked ? texts.off : texts.none, ""];
  };

  const draw = (state) => {
    let busy = false;
    for (const row of list.children) {
      const host = state[row.dataset.host];
      if (!host) continue;
      const id = row.dataset.host;
      if (first && host.wake && host.wake.outcome !== "pending") seen[id] = host.wake.id;
      seen.id = seen[id];
      const [look, text, tone] = describe(host, row.dataset.check !== "none");
      row.className = `host ${look}`;
      const label = row.querySelector(".state");
      label.className = `state ${tone}`;
      if (label.textContent !== text) label.textContent = text;
      const address = row.querySelector(".address span");
      const shown = host.resolved ? `${row.dataset.address} (${host.resolved})` : address.textContent;
      if (address.textContent !== shown) address.textContent = shown;
      row.querySelector(".wol").disabled = look === "waking";
      busy = busy || look === "waking";
    }
    first = false;
    return busy;
  };

  // An old state must not look like the current one.
  const lost = () => {
    for (const row of list.children) {
      row.className = "host";
      const label = row.querySelector(".state");
      label.className = "state bad";
      label.textContent = texts.lost;
    }
  };

  const refresh = async () => {
    clearTimeout(timer);
    if (document.hidden) return;
    const turn = ++latest;
    let wait = 10000;
    try {
      const response = await fetch("/api/state", { headers });
      if (response.status === 401) return location.reload();
      if (!response.ok) throw new Error(response.status);
      const state = await response.json();
      failures = 0;
      if (turn === latest && draw(state)) wait = 2000;
    } catch {
      // A single failure can be a phone changing network.
      if (turn === latest && ++failures > 1) lost();
    }
    if (turn === latest) timer = setTimeout(refresh, wait);
  };

  list.addEventListener("submit", async (event) => {
    event.preventDefault();
    const row = event.target.closest(".host"), label = row.querySelector(".state");
    row.className = "host waking";
    row.querySelector(".wol").disabled = true;
    label.className = "state";
    label.textContent = texts.sending;
    try {
      const response = await fetch(event.target.action, { method: "POST", headers });
      if (!response.ok) return location.reload();
      refresh();
    } catch {
      row.className = "host";
      row.querySelector(".wol").disabled = false;
      label.className = "state bad";
      label.textContent = texts.lost;
    }
  });
  document.addEventListener("visibilitychange", refresh);
  refresh();
}
