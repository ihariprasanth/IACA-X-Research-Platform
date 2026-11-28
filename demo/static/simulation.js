"use strict";
const simulation = $("simulation");
const policyNames = ["fifo", "priority", "fair", "edf", "reactive", "adaptive", "predictive", "max_min", "psis"];
const scenarioNames = ["steady", "ramp", "flash", "capacity_loss", "optional_flood",
  "slow_stock", "noisy_neighbor", "shift", "retry_storm"];
let simulationRows = [];
let labSeries = {};
let selectedRun = null;
let labHistory = [];
let labContext = "";
let streamTimer = null;
const labels = {psis: "PSIS", fifo: "FIFO", edf: "EDF"};
for (const side of ["left", "right"]) {
  simulation.elements[side].replaceChildren(...policyNames.map((key) => new Option(labels[key] || title(key), key)));
}
simulation.elements.scenario.replaceChildren(...scenarioNames.map((key) => new Option(title(key), key)));
simulation.elements.left.value = "psis";
simulation.elements.right.value = "fifo";
simulation.elements.scenario.value = "flash";

function milliseconds(value) { return value === null ? "—" : Math.round(value) + " ms"; }

simulation.addEventListener("submit", async (event) => {
  event.preventDefault();
  const status = $("simulation-status");
  const button = simulation.querySelector("[type=submit]");
  if (button.disabled) return;
  button.disabled = true;
  if (streamTimer === null) status.textContent = "Running two matched traces…";
  status.classList.remove("error");
  const data = Object.fromEntries(new FormData(simulation));
  data.seed = Number(data.seed);
  data.slots = Number(data.slots);
  data.queue_limit = Number(data.queue_limit);
  try {
    const result = await request("/api/simulate", data);
    if (!result.ok) {
      status.classList.add("error");
      status.textContent = result.status === 400 ? "Choose valid settings and two different policies." :
        "HTTP " + result.status + " · " + title(result.data.outcome);
      return;
    }
    simulationRows = result.data.rows;
    selectedRun = {settings: data, rows: simulationRows};
    $("save-run").hidden = false;
    labSeries = result.data.timeline ?? {};
    const context = JSON.stringify({...data, seed: 0});
    if (context !== labContext) labHistory = [];
    labContext = context;
    labHistory = [...labHistory.slice(-29), simulationRows];
    renderLab();
    document.dispatchEvent(new Event("simulation-ready"));
    $("simulation-rows").replaceChildren(...simulationRows.map((row) => {
      const element = document.createElement("tr");
      for (const value of [labels[row.policy] || title(row.policy), "C" + row.category,
        (100 * row.useful_fraction).toFixed(1) + "%", milliseconds(row.p99_ms),
        milliseconds(row.aoi_p95_ms), row.bytes.toLocaleString()]) {
        element.insertCell().textContent = value;
      }
      return element;
    }));
    $("simulation-results").hidden = false;
    $("download").hidden = false;
    status.textContent = title(data.scenario) + " · " + title(data.environment) + " · Seed " + data.seed + " · " + data.slots + " slots";
  } catch {
    status.classList.add("error");
    status.textContent = "Simulation response unavailable.";
  } finally {
    button.disabled = false;
  }
});

$("download").addEventListener("click", () => {
  const columns = Object.keys(simulationRows[0]);
  const escape = (value) => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  const csv = [columns.join(","), ...simulationRows.map((row) => columns.map((key) => escape(row[key])).join(","))];
  const url = URL.createObjectURL(new Blob([csv.join("\r\n") + "\r\n"], {type: "text/csv"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "iacax-simulation.csv";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});


const analytics = JSON.parse($("analytics-data").textContent);
const chartClass = $("chart-class");
const plotPolicy = $("plot-policy");
const metricSelect = $("timeline-metric");
const timeWindow = $("timeline-window");
const dimensions = {x: 58, y: 14, width: 300, height: 131};
const svgNS = "http://www.w3.org/2000/svg";
const policyTitle = (policy) => labels[policy] || (policy === "max_min" ? "Max-min" : title(policy));
const number = (value, digits = 0) => Number(value).toLocaleString(undefined, {maximumFractionDigits: digits});
const percent = (value) => number(value * 100, 1) + "%";
const present = (value) => Number.isFinite(value);

function element(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== null) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function meter(value, max, name, secondary) {
  const bar = element("progress", null, secondary ? "baseline" : "");
  bar.max = max;
  bar.value = value;
  bar.setAttribute("aria-label", name);
  return bar;
}

function bars(target, measures, names) {
  const sections = measures.map(({heading, values, format, max}) => {
    const section = element("div", null, "chart-measure");
    section.append(element("h4", heading));
    const limit = max ?? Math.max(1, ...values.filter(present));
    values.forEach((value, index) => {
      const row = element("div", null, "chart-bar");
      const label = element("span", names[index]);
      const reading = element("strong", present(value) ? format(value) : "No data");
      row.append(label, reading);
      if (present(value)) row.append(meter(value, limit, heading + ", " + names[index], index > 0));
      section.append(row);
    });
    return section;
  });
  target.replaceChildren(...sections);
}

function svgNode(name, attributes, text) {
  const node = document.createElementNS(svgNS, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function svgChart(target, label, xLabel, yLabel, xMax, yMax, decimals = [0, 0]) {
  const {x, y, width, height} = dimensions;
  const svg = svgNode("svg", {viewBox: "0 0 380 194", role: "img", "aria-label": label});
  svg.append(svgNode("title", {}, label));
  const px = (value) => x + width * value / xMax;
  const py = (value) => y + height * (1 - value / yMax);
  for (let i = 0; i <= 4; i++) {
    const fraction = i / 4;
    const lineY = py(yMax * fraction);
    svg.append(svgNode("line", {x1: x, x2: x+width, y1: lineY, y2: lineY, class: "plot-grid"}));
    svg.append(svgNode("text", {x: x-6, y: lineY+4, "text-anchor": "end"}, number(yMax*fraction, decimals[1])));
    svg.append(svgNode("text", {x: px(xMax*fraction), y: y+height+15, "text-anchor": "middle"}, number(xMax*fraction, decimals[0])));
  }
  svg.append(svgNode("text", {x: x+width/2, y: 190, "text-anchor": "middle"}, xLabel));
  svg.append(svgNode("text", {x: 11, y: y+height/2, transform: "rotate(-90 11 " + (y+height/2) + ")",
    "text-anchor": "middle"}, yLabel));
  target.replaceChildren(svg);
  return {svg, px, py};
}

function renderTradeoff(cohort) {
  const points = Object.entries(cohort).filter(([, values]) => present(values[0]) && present(values[2]));
  if (!points.length) {
    $("trade-chart").textContent = "No paired latency and throughput data.";
    plotPolicy.replaceChildren();
    plotPolicy.disabled = true;
    $("trade-detail").textContent = "";
    return;
  }
  const selected = points.some(([name]) => name === plotPolicy.value) ? plotPolicy.value : "psis";
  plotPolicy.disabled = false;
  plotPolicy.replaceChildren(...points.map(([name]) => new Option(policyTitle(name), name)));
  plotPolicy.value = selected;
  const roundUp = (value, step) => Math.max(step, Math.ceil(value / step) * step);
  const maximumX = roundUp(Math.max(...points.map(([, v]) => v[2])), 4);
  const maximumY = roundUp(Math.max(...points.map(([, v]) => v[0])), 400);
  const plot = svgChart($("trade-chart"), "Policy p99 versus useful operations per second",
    "Useful operations / s", "p99 (ms)", maximumX, maximumY, [1, 0]);
  points.sort(([a], [b]) => Number(a === selected) - Number(b === selected));
  for (const [name, values] of points) {
    const focused = name === selected;
    const circle = svgNode("circle", {cx: plot.px(values[2]), cy: plot.py(values[0]), r: focused ? 7 : 4.5,
      class: focused ? "plot-dot active" : "plot-dot"});
    const message = policyTitle(name) + " · " + number(values[2], 2) + " ops/s · " + number(values[0]) + " ms p99";
    circle.append(svgNode("title", {}, message));
    circle.addEventListener("click", () => { plotPolicy.value = name; renderTradeoff(cohort); });
    plot.svg.append(circle);
    if (focused) $("trade-detail").textContent = message;
  }
}

function renderTimeline() {
  const group = analytics.timeline[scenario.value];
  const a = group?.psis;
  const b = group?.[comparator.value];
  if (!a?.length || !b?.length) {
    $("timeline-chart").textContent = "No timeline recorded for this comparison.";
    $("timeline-detail").textContent = "";
    $("timeline-key").replaceChildren();
    timeWindow.disabled = true;
    return;
  }
  const metric = metricSelect.selectedIndex;
  const index = [1, 2, 3][metric];
  const units = ["req/s", "requests", "B/s"][metric];
  const series = [[policyTitle("psis"), a.map((v) => v[index]), "primary"],
                  [policyTitle(comparator.value), b.map((v) => v[index]), "secondary"]];
  if (metric === 0) series.push(["Offered", a.map((v) => v[0]), "offered"]);
  const max = Math.max(1, ...series.flatMap(([, values]) => values));
  const ymax = Math.ceil(max/4) * 4;
  const step = analytics.windowSeconds;
  timeWindow.disabled = false;
  const duration = a.length * step;
  timeWindow.max = String(a.length - 1);
  const windowIndex = Number(timeWindow.value);
  const plot = svgChart($("timeline-chart"), metricSelect.value + " by time window", "Time (s)",
    units, duration, ymax, [0, 1]);
  for (const [name, values, style] of series) {
    plot.svg.append(svgNode("polyline", {class: "plot-line " + style, points: values.map(
      (value, i) => [plot.px((i+.5)*step), plot.py(value)].join(",")).join(" ")}));
  }
  $("timeline-key").replaceChildren(...series.map(([name, , style]) => {
    const item = element("span", null);
    item.append(element("i", null, style), document.createTextNode(name));
    return item;
  }));
  const cursor = plot.px((windowIndex+.5)*step);
  plot.svg.append(svgNode("line", {x1:cursor, x2:cursor, y1:dimensions.y,
    y2:dimensions.y+dimensions.height, class:"plot-cursor"}));
  const from = windowIndex * step;
  const span = from + "–" + (from + step) + " s";
  timeWindow.setAttribute("aria-valuetext", span);
  $("timeline-detail").textContent = span + " · " + series.map(([name, values]) =>
    name + " " + number(values[windowIndex], 2) + " " + units).join(" / ");
}

function renderAnalytics() {
  const record = analytics.summary[scenario.value];
  if (!record) return;
  const cohort = record[chartClass.value] ?? {};
  const names = ["PSIS", policyTitle(comparator.value)];
  const selected = [cohort.psis, cohort[comparator.value]];
  const freshness = [record["1"]?.psis, record["1"]?.[comparator.value]];
  bars($("policy-chart"), [
    {heading: "p99 latency (ms)", values: selected.map((v) => v?.[0]), format: (v) => number(v) + " ms"},
    {heading: "Useful completion", values: selected.map((v) => v?.[1]), format: percent, max: 1},
  ], names);
  bars($("fresh-chart"), [
    {heading: "Snapshot age p95 (ms)", values: freshness.map((v) => v?.[3]), format: (v) => number(v) + " ms"},
  ], names);
  bars($("fair-chart"), [
    {heading: "Completion fairness", values: selected.map((v) => v?.[4]), format: (v) => v.toFixed(3), max: 1},
  ], names);
  renderTradeoff(cohort);
  renderTimeline();
}

for (const control of [scenario, comparator, chartClass]) control.addEventListener("change", renderAnalytics);
metricSelect.addEventListener("change", renderTimeline);
timeWindow.addEventListener("input", renderTimeline);
plotPolicy.addEventListener("change", () => renderTradeoff(analytics.summary[scenario.value][chartClass.value]));
document.addEventListener("benchmarks-ready", renderAnalytics);
if (scenario.value) renderAnalytics();

document.addEventListener("simulation-ready", () => {
  const target = $("simulation-visual");
  const policies = [...new Set(simulationRows.map((row) => row.policy))];
  bars(target, ["Critical", "Snapshot", "Optional"].map((name, category) => ({
    heading: name + " completion", values: policies.map((policy) => simulationRows.find(
      (row) => row.policy === policy && row.category === category)?.useful_fraction),
    format: percent, max: 1,
  })), policies.map(policyTitle));
  target.hidden = false;
});



const evidence = JSON.parse($("final-evidence-data").textContent);
const liveNames = {dependency:"Dependency PSIS", psis:"PSIS", edf:"EDF", fifo:"FIFO"};
const liveStyles = {dependency:"primary", psis:"secondary", edf:"offered", fifo:"fifo"};
const evidenceMetric = $("evidence-metric");
const evidenceRate = $("evidence-rate");
const evidenceDataset = $("evidence-dataset");
const selectedEvidence = () => evidence[evidenceDataset.value];
const signedPoints = (delta) => (delta > 0 ? "+" : "") + (delta*100).toFixed(2) + " pp";
function evidenceRow(values) {
  const row = document.createElement("tr");
  for (const value of values) row.insertCell().textContent = value;
  return row;
}
function evidencePlot() {
  const rates = Object.keys(selectedEvidence()).map(Number);
  const selected = evidenceMetric.value;
  const isLatency = selected === "critical_p95_ms";
  const ymax = isLatency ? Math.ceil(Math.max(...rates.flatMap((rate) =>
    Object.values(selectedEvidence()[rate]).map((row) => row[selected] ?? 0)))/100)*100 || 100 : 100;
  const chart = svgChart($("evidence-chart"), evidenceMetric.selectedOptions[0].textContent + " by offered load",
    "Offered HTTP requests / s", isLatency ? "p95 (ms)" : "On time (%)", Math.max(...rates), ymax);
  for (const [policy, label] of Object.entries(liveNames)) {
    const samples = rates.filter((rate) => present(selectedEvidence()[rate][policy]?.[selected])).map((rate) => {
      const value = selectedEvidence()[rate][policy][selected];
      return {rate, value, x:chart.px(rate), y:chart.py(isLatency ? value : value*100)};
    });
    chart.svg.append(svgNode("polyline", {class:"plot-line "+liveStyles[policy],
      points:samples.map(({x,y}) => x+","+y).join(" ")}));
    for (const {rate, value, x, y} of samples) {
      const point = svgNode("circle", {cx:x,cy:y,r:Number(evidenceRate.value) === rate ? 4 : 2.4,
        class:"evidence-point "+liveStyles[policy]});
      point.append(svgNode("title", {}, label+" · "+rate+" req/s · "+(isLatency ? milliseconds(value) : percent(value))));
      chart.svg.append(point);
    }
  }
}
function evidenceTable() {
  const rate = evidenceRate.value;
  $("evidence-live-rows").replaceChildren(...Object.entries(liveNames).map(([policy, label]) => {
    const data = selectedEvidence()[rate][policy];
    if (!data) return evidenceRow([label, "No data", "—", "—", "—", "—", "—"]);
    return evidenceRow([label, percent(data.critical_ontime), percent(data.background_ontime),
      milliseconds(data.critical_p95_ms), milliseconds(data.reserve_wait_p95_ms),
      milliseconds(data.confirm_wait_p95_ms), data.all_repeats_pass === null ? "—" : data.all_repeats_pass ? "Yes" : "No"]);
  }));
  evidencePlot();
}
if (evidence.live) {
  $("evidence-scope").textContent = number(evidence.simRuns) + " audited simulations and " +
    number(evidence.liveOffers) + " offered requests across " + number(evidence.liveRuns) + " staged localhost runs.";
  if (evidence.controlled) evidenceDataset.options[1].hidden = false;
  const changeDataset = () => {
    const rates = Object.keys(selectedEvidence());
    evidenceRate.replaceChildren(...rates.map((rate) => new Option(rate + " req/s", rate)));
    evidenceRate.value = rates[rates.length-1];
    $("evidence-provenance").textContent = evidenceDataset.value === "controlled"
      ? "Real HTTP and SQLite with injected reserve, confirm and read delays · separate experiment"
      : "Real HTTP and SQLite · synthetic inventory · three repeats per policy and load";
    evidenceTable();
  };
  evidenceDataset.addEventListener("change", changeDataset);
  $("evidence-key").replaceChildren(...Object.entries(liveNames).map(([policy, label]) => {
    const node = element("span", null);
    node.append(element("i", null, liveStyles[policy]), document.createTextNode(label));
    return node;
  }));
  $("evidence-sim-rows").replaceChildren(...Object.entries(evidence.simulator).map(([label, data]) =>
    evidenceRow([title(label), signedPoints(data.on_time_fraction.paired_delta),
      data.on_time_fraction.ci95.map(signedPoints).join(" to "),
      signedPoints(data.optional_completion.paired_delta)])));
  evidenceRate.addEventListener("change", evidenceTable);
  evidenceMetric.addEventListener("change", evidencePlot);
  changeDataset();
} else {
  $("evidence-scope").textContent = "The staged benchmark results are not available in this build.";
  evidenceMetric.disabled = evidenceRate.disabled = true;
}



const streamButton = $("stream-runs");

function tickLab() {
  if (document.hidden || simulation.querySelector("[type=submit]").disabled) return;
  const previous = Number(simulation.elements.seed.value);
  simulation.elements.seed.value = (previous + 1 + crypto.getRandomValues(new Uint32Array(1))[0] % 999999) % 1000000;
  simulation.requestSubmit();
}

streamButton.addEventListener("click", () => {
  if (streamTimer === null) {
    simulation.elements.slots.value = "80";
    streamTimer = setInterval(tickLab, 1000);
    tickLab();
    streamButton.setAttribute("aria-pressed", "true");
    streamButton.textContent = "Pause stream";
  } else {
    clearInterval(streamTimer);
    streamTimer = null;
    streamButton.setAttribute("aria-pressed", "false");
    streamButton.textContent = "Start 1 s stream";
  }
});

function labTotals(rows, policy) {
  const category = $("lab-class").value;
  const matching = rows.filter((r) => r.policy === policy && (category === "all" || String(r.category) === category));
  const total = (key) => matching.reduce((sum, row) => sum + row[key], 0);
  const offered = total("offered");
  const useful = total("useful");
  const rejected = total("rejected");
  const shed = total("dropped") + total("coalesced");
  return {offered, useful, rejected, shed, bytes: total("bytes"),
    other: Math.max(0, offered - useful - rejected - shed),
    ontime: offered ? 1 - total("misses") / offered : null,
    p99: rows.find((r) => r.policy === policy && r.category === (category === "all" ? 0 : Number(category)))?.p99_ms ?? null};
}

function labDonut(policy, totals) {
  const article = element("div", null, "lab-donut");
  article.append(element("h4", policyTitle(policy)));
  if (!totals.offered) {
    article.append(element("p", "No matching offers."));
    return article;
  }
  const entries = [["Useful", totals.useful], ["Rejected", totals.rejected],
    ["Dropped / coalesced", totals.shed], ["Other outcomes", totals.other]];
  const svg = svgNode("svg", {viewBox:"0 0 96 96", role:"img",
    "aria-label":entries.map(([label, value]) => label + ": " + value).join(", ")});
  let start = 0;
  entries.forEach(([, value], index) => {
    const length = 100 * value / totals.offered;
    if (length > 0) svg.append(svgNode("circle", {cx:48,cy:48,r:35,fill:"none",
      "stroke-width":12,pathLength:100,"stroke-dasharray":length+" "+(100-length),
      "stroke-dashoffset":-start,transform:"rotate(-90 48 48)",class:"ring-"+index}));
    start += length;
  });
  svg.append(svgNode("text", {x:48,y:51,"text-anchor":"middle"}, number(totals.offered)));
  const key = element("ul", null, "donut-key");
  entries.forEach(([label, value], i) => {
    const row = element("li", null);
    row.append(element("i", null, "swatch-"+i), document.createTextNode(label + " · " + value));
    key.append(row);
  });
  article.append(svg, key);
  return article;
}

function labLines(id, datasets, xlabel, ylabel, max, xmax) {
  const chart = svgChart($(id), ylabel + " by " + xlabel, xlabel, ylabel, xmax, max);
  for (const [index, [name, values]] of datasets.entries()) {
    let segment = [];
    const draw = () => {
      if (!segment.length) return;
      const kind = index ? "secondary" : "primary";
      if (segment.length === 1) {
        const point = svgNode("circle", {cx:segment[0][0],cy:segment[0][1],r:3,class:"evidence-point "+kind});
        point.append(svgNode("title", {}, name));
        chart.svg.append(point);
      } else {
        const line = svgNode("polyline", {class:"plot-line "+kind,points:segment.map((p)=>p.join(",")).join(" ")});
        line.append(svgNode("title", {}, name));
        chart.svg.append(line);
      }
      segment = [];
    };
    values.forEach((value, i) => {
      if (present(value)) segment.push([chart.px(i+1),chart.py(value)]);
      else draw();
    });
    draw();
  }
}

function renderLab() {
  if (!simulationRows.length) return;
  $("lab-analysis").hidden = false;
  const names = [...new Set(simulationRows.map((r) => r.policy))];
  const sums = names.map((name) => labTotals(simulationRows, name));
  const primary = sums[0], baseline = sums[1];
  const format = (value, fn) => present(value) ? fn(value) : "—";
  const metrics = [
    ["On-time share", "ontime", percent, 1],
    [$("lab-class").value === "all" ? "Critical p99" : "Class p99", "p99", milliseconds, -1],
    ["Wire bytes", "bytes", number, -1],
    ["Rejected offers", "rejected", number, -1],
  ];
  $("lab-kpis").replaceChildren(...metrics.map(([label, key, fmt, direction]) => {
    const card = element("article", null, "metric");
    const a = primary[key], b = baseline[key];
    const score = present(a) && present(b) ? Math.sign((a-b)*direction) : 0;
    card.append(element("h3", label), element("strong", format(a, fmt)),
      element("small", policyTitle(names[0]) + " vs " + policyTitle(names[1]) + " " + format(b, fmt)),
      element("small", score > 0 ? "Improved" : score < 0 ? "Worse" : "No change / unavailable",
        score > 0 ? "lab-good" : score < 0 ? "lab-bad" : ""));
    return card;
  }));
  $("lab-donuts").replaceChildren(...names.map((name,i) => labDonut(name, sums[i])));
  const axis = $("lab-axis").value;
  const timelines = names.map((name) => [policyTitle(name), (labSeries[name] ?? []).map((row) => row[axis])]);
  if (timelines[0][1].length) labLines("lab-timeline", timelines, "Simulated seconds",
    axis === "queue" ? "Peak queue" : $("lab-axis").selectedOptions[0].textContent + " / s",
    Math.max(4, Math.ceil(Math.max(...timelines.flatMap(([, values])=>values))/4)*4), timelines[0][1].length);
  else $("lab-timeline").textContent = "Timeline unavailable. Start the current server build.";
  const trends = names.map((name) => [policyTitle(name), labHistory.map((rows) => {
    const rate = labTotals(rows,name).ontime;
    return rate === null ? null : rate*100;
  })]);
  labLines("lab-history", trends, "Run", "On time (%)", 100, Math.max(4,labHistory.length));
  const list = element("ol", null);
  for (const rows of labHistory) list.append(element("li", "Seed " + rows[0].seed + " · " +
    names.map((name) => policyTitle(name) + " " + format(labTotals(rows,name).ontime, percent)).join(" / ")));
  $("lab-history-data").replaceChildren(list);
}

$("lab-class").addEventListener("change", renderLab);
$("lab-axis").addEventListener("change", renderLab);


const savedKey = "iacax-saved-experiments-v1";
const savedA = $("saved-a"), savedB = $("saved-b"), savedStatus = $("saved-status");
let savedRuns = [];
try {
  const existing = JSON.parse(localStorage.getItem(savedKey) || "[]");
  if (Array.isArray(existing)) savedRuns = existing.filter((run) => run?.settings && Array.isArray(run.rows)).slice(0,20);
} catch { /* Storage can be disabled. */ }

const settingLabels = {scenario:"Workload",environment:"Environment",left:"Policy A",right:"Policy B",
  seed:"Seed",slots:"Slots",queue_limit:"Queue limit"};

function compareSaved() {
  const a = savedRuns[Number(savedA.value)], b = savedRuns[Number(savedB.value)];
  $("restore-run").disabled = !a;
  $("saved-comparison").hidden = !a || !b;
  if (!a || !b) return;
  const rows = Object.entries(settingLabels).map(([key,label]) => {
    const row = evidenceRow([label,a.settings[key],b.settings[key]]);
    if (a.settings[key] !== b.settings[key]) row.className = "setting-diff";
    return row;
  });
  const metric = (run, key, format) => {
    const row = run.rows.find((r) => r.category === 0 && r.policy === run.settings.left);
    if (!row || row[key] == null) return "—";
    return format(row[key],row);
  };
  for (const [label,key,format] of [
    ["Policy A critical on time", "misses", (v,r)=>percent(1-v/r.offered)],
    ["Policy A critical p99", "p99_ms", milliseconds],
    ["Policy A critical rejected", "rejected", (v)=>number(v)],
  ]) rows.push(evidenceRow([label,metric(a,key,format),metric(b,key,format)]));
  $("saved-rows").replaceChildren(...rows);
}
function showSaved() {
  for (const [index, select] of [savedA,savedB].entries()) {
    select.replaceChildren(...savedRuns.map(({settings:s},i)=>new Option(
      title(s.scenario)+" · "+title(s.environment)+" · "+s.seed+" · "+s.left.toUpperCase()+"/"+s.right.toUpperCase(), i)));
    select.value = String(Math.min(index,savedRuns.length-1));
    select.disabled = !savedRuns.length;
  }
  compareSaved();
}
for (const select of [savedA,savedB]) select.addEventListener("change", compareSaved);
$("save-run").addEventListener("click", () => {
  if (!selectedRun) return;
  savedRuns = [selectedRun,...savedRuns.filter((run)=>JSON.stringify(run.settings)!==JSON.stringify(selectedRun.settings))].slice(0,20);
  try {
    localStorage.setItem(savedKey,JSON.stringify(savedRuns));
    savedStatus.textContent = "Saved locally. Choose two runs to compare.";
  } catch { savedStatus.textContent = "Saved for this tab. Browser storage is unavailable."; }
  showSaved();
});
$("restore-run").addEventListener("click", () => {
  const run = savedRuns[Number(savedA.value)];
  if (!run) return;
  if (streamTimer !== null) streamButton.click();
  for (const [key,value] of Object.entries(run.settings)) simulation.elements[key].value = value;
  location.hash = "#run";
});
showSaved();

const platformData = JSON.parse($("platform-evidence-data").textContent);
const platformCase = $("platform-case");
function displayPlatform() {
  const record = platformData.cases?.[platformCase.value];
  if (!record) return;
  $("platform-status").textContent = record.label+" · "+record.repeats+" repeats per policy · critical deadline 140 ms";
  const names = record.policies.map((row) => row.policy.toUpperCase());
  bars($("platform-chart"), [
    {heading:"Critical on time",values:record.policies.map((row)=>row.critical),format:percent,max:1},
    {heading:"Background on time",values:record.policies.map((row)=>row.background),format:percent,max:1},
    {heading:"Critical p95 (ms)",values:record.policies.map((row)=>row.p95),format:milliseconds},
  ],names);
  $("platform-rows").replaceChildren(...record.policies.map((row)=>{
    const values = [row.policy.toUpperCase(),percent(row.critical),percent(row.background),
      milliseconds(row.p95),milliseconds(row.confirm),
      signedPoints(row.delta)+" ["+row.ci.map(signedPoints).join(", ")+"]"];
    const tr = evidenceRow(values);
    tr.lastElementChild.className = row.ci[0] > 0 ? "lab-good" : row.ci[1] < 0 ? "lab-bad" : "";
    return tr;
  }));
  const target = $("platform-trace");
  if (!record.trace) { target.textContent = "No completed request timing."; return; }
  const t = record.trace;
  bars(target, [{heading:"Stage durations (ms)",values:t.values,format:milliseconds}], t.labels);
  target.append(element("small","Trace "+t.id));
}
if (platformData.cases) {
  platformCase.replaceChildren(...Object.entries(platformData.cases).map(([key,row])=>new Option(row.label,key)));
  platformCase.addEventListener("change",displayPlatform);
  displayPlatform();
} else {
  platformCase.disabled = true;
  $("platform-status").textContent = "Matched benchmark data is unavailable.";
}


