"use strict";
const $ = (id) => document.getElementById(id);
const checkout = $("checkout");
const publish = $("publish");
const scenario = $("scenario");
const comparator = $("comparator");
const human = (value) => value.replaceAll("_", " ");
const title = (value) => human(value).replace(/^./, (char) => char.toUpperCase());
let rows = [];
let bearer = "";
let authGeneration = 0;

async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  };
  const generation = authGeneration;
  if (bearer) options.headers = {...options.headers, Authorization: "Bearer " + bearer};
  const response = await fetch(path, options);
  const data = await response.json();
  if (generation !== authGeneration) throw new Error("Tenant changed");
  if (response.status === 401) $("access-panel").hidden = false;
  return {ok: response.ok, status: response.status, data};
}

function renderBenchmarks() {
  const metrics = [
    ["Critical p99", 0, "p99_ms", (x) => Math.round(x).toLocaleString() + " ms"],
    ["Critical completion", 0, "useful_fraction", (x) => (100 * x).toFixed(1) + "%"],
    ["Snapshot age p95", 1, "aoi_p95_ms", (x) => Math.round(x).toLocaleString() + " ms"],
    ["Optional completion", 2, "useful_fraction", (x) => (100 * x).toFixed(1) + "%"],
  ];
  const cards = metrics.map(([heading, category, metric, format]) => {
    const row = rows.find((r) => r.scenario === scenario.value && r.comparator === comparator.value &&
      Number(r.category) === category && r.metric === metric);
    const card = document.createElement("article");
    card.className = "metric";
    const label = document.createElement("h3");
    label.textContent = heading;
    card.append(label);
    if (!row) { card.append("Unavailable"); return card; }
    const maximum = metric === "useful_fraction" ? 1 : Math.max(Number(row.psis), Number(row.baseline), 1);
    for (const [key, name] of [["psis", "PSIS"], ["baseline", "Baseline"]]) {
      const number = document.createElement(key === "psis" ? "strong" : "small");
      number.textContent = format(Number(row[key]));
      const bar = document.createElement("progress");
      bar.max = maximum;
      bar.value = Number(row[key]);
      bar.className = key;
      bar.setAttribute("aria-label", heading + ", " + name);
      card.append(number, bar);
    }
    return card;
  });
  $("cards").replaceChildren(...cards);
}

async function loadBenchmarks() {
  try {
    const result = await request("/api/benchmarks");
    if (!result.ok) throw new Error();
    rows = result.data.rows;
    const scenarios = [...new Set(rows.map((row) => row.scenario))];
    scenario.replaceChildren(...scenarios.map((name) => new Option(title(name), name)));
    scenario.value = "flash";
    renderBenchmarks();
    document.dispatchEvent(new Event("benchmarks-ready"));
    $("bench-status").textContent = "Critical p99 includes completed requests. Completion includes all offers.";
  } catch {
    $("bench-status").textContent = "Benchmark data could not be loaded.";
  }
}

async function refresh() {
  const [snapshot, audit] = await Promise.all([request("/api/snapshot"), request("/api/outcomes")]);
  if (!snapshot.ok || !audit.ok) throw new Error();
  $("stock").textContent = snapshot.data.quantity;
  $("version").textContent = snapshot.data.version;
  publish.elements.expected_version.value = snapshot.data.version;
  const items = audit.data.events.map((event) => {
    const tr = document.createElement("tr");
    tr.insertCell().textContent = event.sequence;
    tr.insertCell().textContent = title(event.operation);
    tr.insertCell().textContent = event.status;
    const badge = document.createElement("span");
    badge.className = "outcome " + (event.status >= 400 ? "failure" : event.replayed ? "replay" : "success");
    badge.textContent = title(event.outcome) + (event.replayed ? " (replay)" : "");
    tr.insertCell().append(badge);
    tr.insertCell().textContent = event.version ?? "—";
    return tr;
  });
  if (!items.length) {
    const row = document.createElement("tr");
    const cell = row.insertCell();
    cell.colSpan = 5;
    cell.textContent = "Submit a checkout or publish a snapshot to inspect its outcome.";
    items.push(row);
  }
  $("events").replaceChildren(...items);
  renderOutcomeMix(audit.data.events);
}

function status(message, error = false) {
  $("response").textContent = message;
  $("response").classList.toggle("error", error);
}

async function submit(event, path, values) {
  event.preventDefault();
  const button = event.submitter;
  if (button) button.disabled = true;
  let result;
  try {
    result = await request(path, values);
    const {outcome, replayed, version} = result.data;
    status("HTTP " + result.status + " · " + title(outcome) +
      (replayed ? " · Stored result replayed" : "") +
      (version === undefined ? "" : " · Version " + version), !result.ok);
    await refresh();
  } catch {
    status(result ? "HTTP " + result.status + " · Live state refresh failed." :
      "Response unavailable. Retry the checkout with the same key.", true);
  } finally {
    if (button) button.disabled = false;
  }
}

function setKey() { checkout.elements.key.value = crypto.randomUUID(); }
$("new-key").addEventListener("click", setKey);
$("refresh").addEventListener("click", () => refresh().then(() => status("Live state refreshed."))
  .catch(() => status("Live state could not be refreshed.", true)));
checkout.addEventListener("submit", (event) => submit(event, "/api/checkout", {
  key: checkout.elements.key.value, quantity: Number(checkout.elements.quantity.value),
}));
publish.addEventListener("submit", (event) => submit(event, "/api/publish", {
  expected_version: Number(publish.elements.expected_version.value),
  quantity: Number(publish.elements.quantity.value),
}));
scenario.addEventListener("change", renderBenchmarks);
comparator.addEventListener("change", renderBenchmarks);
$("tenant-access").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = event.currentTarget.elements.token;
  bearer = input.value;
  input.value = "";
  authGeneration += 1;
  $("stock").textContent = "—";
  $("version").textContent = "—";
  publish.elements.expected_version.value = "";
  $("events").replaceChildren();
  $("outcome-visual").hidden = true;
  setKey();
  try {
    await refresh();
    status("Tenant connected.");
  } catch {
    status("Tenant connection unavailable. Check the token and try again.", true);
  }
});
setKey();
loadBenchmarks();
refresh().then(() => status("Local API ready.")).catch(() => status("Live state unavailable.", true));




function updateNavigation() {
  const section = ["#run", "#evidence", "#sandbox", "#documentation", "#experiments"].includes(location.hash) ? location.hash : "#benchmarks";
  for (const link of document.querySelectorAll(".sidebar nav a")) {
    if (link.hash === section) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
window.addEventListener("hashchange", updateNavigation);
updateNavigation();

function renderOutcomeMix(events) {
  const mix = $("outcome-visual");
  mix.hidden = !events.length;
  if (!events.length) return;
  const counts = [0, 0, 0];
  for (const event of events) counts[event.status >= 400 ? 2 : event.replayed ? 1 : 0]++;
  mix.replaceChildren(...["Applied", "Replayed", "Rejected"].map((label, i) => {
    const part = document.createElement("div");
    const heading = document.createElement("span");
    heading.textContent = label + " · " + counts[i];
    const bar = document.createElement("progress");
    bar.setAttribute("aria-label", label + " requests");
    bar.value = counts[i];
    bar.max = events.length;
    bar.className = ["applied", "baseline", "rejected"][i];
    part.append(heading, bar);
    return part;
  }));
}



