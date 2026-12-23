"use strict";
const csrf = document.querySelector("meta[name=csrf]").content;

const https = document.getElementById("needs-https");
if (https && location.protocol !== "https:") https.hidden = false;

const current = document.querySelector("nav [aria-current]");
if (current) current.parentElement.scrollLeft = current.offsetLeft - 16;

document.addEventListener("submit", (event) => {
  const text = event.target.dataset.confirm;
  if (text && !confirm(text)) event.preventDefault();
});

// Fields that only matter for one of the radio choices.
for (const field of document.querySelectorAll("[data-when]")) {
  const [name, value] = field.dataset.when.split("=");
  const radios = document.querySelectorAll(`input[name="${name}"]`);
  const update = () => {
    field.hidden = ![...radios].some((radio) => radio.checked && radio.value === value);
  };
  radios.forEach((radio) => radio.addEventListener("change", update));
  update();
}

const list = document.getElementById("hosts");
if (list) {
  const headers = { Accept: "application/json", "X-CSRF-Token": csrf };
  const seen = {}; // last wake id known when the page opened: older results are history
  let first = true, timer, latest = 0;

  const describe = (host, checked) => {
    const wake = host.wake;
    if (wake && wake.outcome === "pending") return ["waking", `Waking, ${wake.seconds} s`, ""];
    const fresh = wake && wake.id !== seen.id;
    if (host.online) return ["on", fresh && wake.outcome === "ok" ? wake.detail : "On", "good"];
    if (fresh && wake.outcome === "ko") return ["", wake.detail, "bad"];
    if (fresh && wake.outcome === "sent") return ["", "Packet sent", ""];
    return ["", checked ? "Off" : "No online check", ""];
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
      row.querySelector(".wol").disabled = look === "waking";
      busy = busy || look === "waking";
    }
    first = false;
    return busy;
  };

  const refresh = async () => {
    clearTimeout(timer);
    if (document.hidden) return;
    const turn = ++latest;
    let wait = 10000;
    try {
      const response = await fetch("/api/state", { headers });
      if (response.status === 401) return location.reload();
      if (response.ok && turn === latest && draw(await response.json())) wait = 2000;
    } catch { /* connection lost: try again later */ }
    if (turn === latest) timer = setTimeout(refresh, wait);
  };

  list.addEventListener("submit", async (event) => {
    event.preventDefault();
    const row = event.target.closest(".host"), label = row.querySelector(".state");
    row.className = "host waking";
    row.querySelector(".wol").disabled = true;
    label.className = "state";
    label.textContent = "Sending packet";
    try {
      const response = await fetch(event.target.action, { method: "POST", headers });
      if (!response.ok) return location.reload();
      refresh();
    } catch {
      row.className = "host";
      row.querySelector(".wol").disabled = false;
      label.className = "state bad";
      label.textContent = "The application cannot be reached. Check your connection or VPN";
    }
  });
  document.addEventListener("visibilitychange", refresh);
  refresh();
}
