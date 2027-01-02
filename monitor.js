"use strict";

const byId = (id) => document.getElementById(id);
const isSnapshot = document.body.dataset.mode === "snapshot";
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2, minimumFractionDigits: 0 });
const axis = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const dateFormat = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" });
const state = { view: "current", selected: null, data: null, trend: [], refreshPending: false };

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function formatFiscalYears(text) {
  return text.replace(/\b(\d{4})[-–](\d{4}|\d{2})\b(?![-–]\d)/g, (range, start, end) => {
    const following = String(Number(start) + 1);
    return following.endsWith(end) ? `${start} to ${following}` : range;
  });
}

function dollars(amount, signed = false) {
  const number = Number(amount);
  if (amount == null) return "Unavailable";
  return (number < 0 ? "−" : signed && number > 0 ? "+" : "") + usd.format(Math.abs(number));
}

function percent(amount) {
  const number = Number(amount);
  return (number < 0 ? "−" : number > 0 ? "+" : "") + Math.abs(number).toFixed(2) + "%";
}

function sourceLink(label, href) {
  const url = new URL(href);
  if (url.protocol !== "https:" || !["www.nj.gov", "nj.gov", "web.archive.org", "resources.finalsite.net"].includes(url.hostname)) {
    throw new Error("Unexpected evidence link.");
  }
  const link = node("a", "", label);
  link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener";
  link.setAttribute("aria-label", label + " (opens in a new tab)");
  return link;
}

function populate(select, choices) {
  const selected = select.value;
  select.replaceChildren(...choices.map(([value, label]) => new Option(label, value)));
  if (choices.some(([value]) => value === selected)) select.value = selected;
}

function currentCategory(key) {
  return state.data.categories.find((category) => category.key === key);
}

function pdfLabel(source) {
  return `${source.archived_at ? "Archived NJDOE" : "NJDOE"} ${formatFiscalYears(source.edition)} PDF · p. ${source.page}`;
}

function status() {
  const { last_attempt, last_success } = state.data.update;
  const error = last_attempt?.status === "failed";
  const label = last_success
    ? "Last successful check " + dateFormat.format(new Date(last_success))
    : "No completed source check yet.";
  const message = error ? "Last check failed. " + label : label;
  const report = state.data.reports.at(-1);
  const edition = report ? " · Latest report " + formatFiscalYears(report.edition) : "";
  if (isSnapshot) {
    byId("status").textContent = "Published data snapshot · " + label + edition;
    return;
  }
  byId("status").textContent = state.refreshPending ? "Checking NJDOE indexes and PDFs…" : message + edition;
  byId("status").classList.toggle("failed", error && !state.refreshPending);
  byId("update-detail").hidden = !error || state.refreshPending;
  byId("update-detail").textContent = error ? last_attempt.detail : "";
}

function sourceCard(observation, fiscalYear) {
  const card = node("div", "source");
  card.append(node("dt", "", formatFiscalYears(fiscalYear)), node("dd", "amount", dollars(observation?.amount)));
  if (observation) {
    const citation = node("dd");
    citation.append(sourceLink(pdfLabel(observation), observation.url));
    card.append(citation, node("dd", "small", `${observation.column} column · ${observation.account}`));
    card.append(node("dd", "small", observation.source_label));
  } else {
    card.append(node("dd", "small", "No verified figure for this year."));
  }
  return card;
}

function section(heading, copy, className) {
  const element = node("section", "detail-section");
  element.append(node("h3", "", heading), node("p", className, copy));
  return element;
}

function flagLabel(item) {
  if (item.flagged) return item.direction === "increase" ? "Flagged increase" : "Flagged decrease";
  if (item.state === "missing") return "Unavailable";
  if (item.state === "review") return "Needs review";
  return "Unflagged";
}

function changeLabel(item) {
  if (item.delta == null) return "";
  return dollars(item.delta, true) + (item.percent == null ? "" : ` (${percent(item.percent)})`);
}

function renderDetail(item) {
  const detail = byId("detail");
  detail.hidden = !item;
  byId("trend").hidden = !item;
  if (!item) {
    state.trend = [];
    return;
  }
  const category = currentCategory(item.category);
  const heading = node("div", "detail-heading");
  const title = node("h2", "", category.label);
  title.id = "detail-heading";
  title.tabIndex = -1;
  const period = formatFiscalYears(`${item.prior_year} and ${item.year}`);
  heading.append(node("p", "period", `${state.data.stages[item.stage]} · ${period}`), title);
  const measures = node("div", "measure-row");
  measures.append(node("span", "delta", changeLabel(item) || "Change unavailable"),
    node("span", item.flagged ? "flag" : "small", flagLabel(item)));
  heading.append(measures);
  const figures = node("dl", "sources");
  figures.append(sourceCard(item.prior, item.prior_year), sourceCard(item.current, item.year));
  const parts = [heading, figures];
  if (item.state !== "comparable") parts.push(section("Why the comparison needs review", formatFiscalYears(item.note)));
  if (item.flagged || item.context?.length) {
    const evidence = section("Student and family relevance", category.relevance);
    evidence.append(node("p", "evidence-status", item.evidence_status));
    for (const annotation of item.context) {
      const extra = node("div", "context");
      extra.append(node("p", "", formatFiscalYears(annotation.text)),
        sourceLink(`${formatFiscalYears(annotation.title)} · p. ${annotation.page}`, annotation.url));
      evidence.append(extra);
    }
    evidence.append(node("p", "", item.effect_status));
    parts.push(evidence);
    if (item.question) {
      const question = item.question
        .replace(`from ${item.prior_year} to ${item.year}`, `between fiscal years ${item.prior_year} and ${item.year}`)
        .replace(`between ${item.prior_year} and ${item.year}`, `between fiscal years ${item.prior_year} and ${item.year}`);
      parts.push(section("Question for the Board of Education", formatFiscalYears(question), "question"));
    }
  }
  const count = item.flags_through_year;
  const increases = `${count.increase} flagged ${count.increase === 1 ? "increase" : "increases"}`;
  const decreases = `${count.decrease} flagged ${count.decrease === 1 ? "decrease" : "decreases"}`;
  const recurrence = `${increases} and ${decreases} through ${formatFiscalYears(item.year)} for this account and budget basis.`;
  parts.push(section("Screening history", recurrence));
  byId("detail-content").replaceChildren(...parts);

  state.trend = state.data.coverage.filter((entry) => entry.stage === item.stage && entry.category === item.category);
  const missing = state.trend.filter((entry) => entry.state !== "verified").length;
  const range = formatFiscalYears(`${state.trend[0].year} through ${state.trend.at(-1).year}`);
  const chartText = missing
    ? `${range}. ${missing} ${missing === 1 ? "year" : "years"} missing or under review. Gaps break the line.`
    : `${range}. All ${state.trend.length} annual amounts verified.`;
  byId("trend-heading").textContent = `${category.label} over time`;
  byId("trend-caption").textContent = chartText;
  byId("trend-chart").setAttribute("aria-label", `${category.label}, ${state.data.stages[item.stage]}. ${chartText} Annual values and sources follow in a table.`);
  byId("trend-values").replaceChildren(...state.trend.map((entry) => {
    const row = node("tr");
    const label = node("th", "", formatFiscalYears(entry.year));
    label.scope = "row";
    const evidence = node("td");
    if (entry.observation) {
      const source = entry.observation;
      evidence.append(sourceLink(pdfLabel(source), source.url));
      if (entry.reason) evidence.append(node("p", "small", entry.reason));
    } else {
      evidence.textContent = entry.reason;
    }
    row.append(label, node("td", "", dollars(entry.observation?.amount)), evidence);
    return row;
  }));
  drawTrend();
}

function drawTrend() {
  if (byId("detail").hidden || !state.trend.length) return;
  const canvas = byId("trend-chart");
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const deviceScale = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * deviceScale);
  canvas.height = Math.round(height * deviceScale);
  const chart = canvas.getContext("2d");
  chart.scale(deviceScale, deviceScale);
  chart.font = "11px system-ui";
  const points = state.trend.map((entry) => entry.state === "verified" ? Number(entry.observation.amount) : null);
  const amounts = points.filter((amount) => amount !== null);
  if (!amounts.length) {
    chart.fillStyle = "#36524a";
    chart.fillText("No verified annual amounts", 5, 30);
    return;
  }
  const labels = state.trend.map((entry) => formatFiscalYears(entry.year));
  const labelWidth = Math.max(...labels.map((label) => chart.measureText(label).width));
  const left = Math.max(48, labelWidth / 2 + 4);
  const right = Math.max(14, labelWidth / 2 + 4);
  const top = 10;
  const bottom = height - 25;
  const minimum = Math.min(...amounts);
  const maximum = Math.max(...amounts);
  const padding = Math.max((maximum - minimum) * .12, 1);
  const lower = minimum - padding;
  const upper = maximum + padding;
  const x = (index) => left + (width - left - right) * index / Math.max(points.length - 1, 1);
  const y = (value) => bottom - (bottom - top) * (value - lower) / (upper - lower);
  chart.textBaseline = "middle";
  for (let line = 0; line < 4; line += 1) {
    const level = lower + (upper - lower) * line / 3;
    chart.beginPath();
    chart.strokeStyle = "#ccdcd5";
    chart.moveTo(left, y(level));
    chart.lineTo(width - right, y(level));
    chart.stroke();
    chart.fillStyle = "#36524a";
    chart.fillText(`$${axis.format(level)}`, 0, y(level));
  }
  const step = Math.max(1, Math.ceil((points.length - 1) * (labelWidth + 12) / (width - left - right)));
  chart.textAlign = "center";
  points.forEach((amount, index) => {
    const last = points.length - 1;
    if (index === 0 || index === last || (index % step === 0 && last - index >= step)) {
      chart.fillStyle = "#36524a";
      chart.fillText(labels[index], x(index), height - 10);
    }
    if (amount === null) return;
    chart.strokeStyle = "#064e3b";
    chart.fillStyle = "#064e3b";
    chart.lineWidth = 2;
    if (index && points[index - 1] !== null) {
      chart.beginPath();
      chart.moveTo(x(index - 1), y(points[index - 1]));
      chart.lineTo(x(index), y(amount));
      chart.stroke();
    }
    chart.beginPath();
    chart.arc(x(index), y(amount), 3, 0, Math.PI * 2);
    chart.fill();
  });
}

function resultButton(item) {
  const button = node("button", "result");
  button.type = "button";
  button.setAttribute("aria-pressed", String(state.selected === item.key));
  button.setAttribute("aria-controls", "detail");
  const top = node("span", "result-top");
  top.append(node("span", "result-title", currentCategory(item.category).label),
    node("span", "result-year", formatFiscalYears(item.year)));
  const bottom = node("span", "result-bottom");
  bottom.append(node("span", "delta", changeLabel(item)),
    node("span", item.flagged ? "flag" : "", flagLabel(item)));
  button.append(top, bottom);
  button.addEventListener("click", () => {
    state.selected = item.key;
    byId("results").querySelector("[aria-pressed='true']")?.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-pressed", "true");
    renderDetail(item);
    if (window.matchMedia("(max-width: 860px)").matches) byId("detail-heading").focus();
  });
  const listItem = node("li");
  listItem.append(button);
  return listItem;
}

function renderComparisons() {
  const stage = byId("stage").value;
  const category = byId("category").value;
  const direction = byId("direction").value;
  const isCurrent = state.view === "current";
  const focusYear = isCurrent ? state.data.latest[stage] : byId("year").value;
  const showAll = !isCurrent && byId("all-comparisons").checked;
  const items = state.data.comparisons.filter((item) =>
    item.stage === stage && (focusYear === "all" || focusYear === item.year) &&
    (category === "all" || category === item.category) &&
    (direction === "all" || direction === item.direction) && (showAll || item.flagged)
  ).sort((a, b) => b.year.localeCompare(a.year) || Math.abs(Number(b.delta)) - Math.abs(Number(a.delta)));
  const subject = showAll ? ["comparison", "comparisons"] : ["flag", "flags"];
  byId("feed-heading").textContent = isCurrent && focusYear ? `${formatFiscalYears(focusYear)} flags` : isCurrent ? "Current flags" : "Year-to-year history";
  byId("feed-summary").textContent = `${items.length} ${subject[items.length === 1 ? 0 : 1]}`;
  const empty = byId("feed-empty");
  empty.hidden = items.length > 0;
  empty.textContent = !focusYear ? "Run a source refresh to populate this budget basis."
    : `No ${subject[1]} match these filters.`;
  const selected = items.find((item) => item.key === state.selected) ?? items[0];
  state.selected = selected?.key ?? null;
  byId("results").replaceChildren(...items.map(resultButton));
  renderDetail(selected);
}

function renderCoverage() {
  const stage = byId("stage").value;
  const category = byId("category").value;
  const categories = state.data.categories.filter((entry) => category === "all" || entry.key === category);
  const covered = state.data.coverage.filter((row) =>
    row.stage === stage && categories.some((entry) => entry.key === row.category));
  const verified = covered.filter((row) => row.state === "verified").length;
  const gaps = covered.filter((row) => row.state !== "verified");
  byId("coverage-summary").textContent = `${verified} of ${covered.length} year and account values verified for ${state.data.stages[stage].toLowerCase()}.`;
  const table = byId("coverage-table");
  const head = node("thead");
  const header = node("tr");
  for (const title of ["Fiscal year", ...categories.map((entry) => entry.label)]) {
    const cell = node("th", "", title);
    cell.scope = "col";
    header.append(cell);
  }
  head.append(header);
  const body = node("tbody");
  for (const fy of state.data.years) {
    const row = node("tr");
    const heading = node("th", "", formatFiscalYears(fy));
    heading.scope = "row";
    row.append(heading);
    for (const cell of covered.filter((item) => item.year === fy)) {
      const td = node("td");
      if (cell.state === "verified") {
        const label = `${formatFiscalYears(fy)} ${currentCategory(cell.category).label}, ${dollars(cell.observation.amount)}, PDF page ${cell.observation.page}`;
        const link = sourceLink(label, cell.observation.url);
        link.textContent = dollars(cell.observation.amount);
        td.append(link);
      } else {
        td.textContent = cell.state === "review" ? "Needs review" : "Missing";
      }
      row.append(td);
    }
    body.append(row);
  }
  table.replaceChildren(head, body);
  const groupGaps = new Map();
  for (const entry of gaps) {
    const heading = `${formatFiscalYears(entry.year)} · ${entry.reason}`;
    const names = groupGaps.get(heading) ?? [];
    names.push(currentCategory(entry.category).label);
    groupGaps.set(heading, names);
  }
  byId("gap-list").replaceChildren(...(groupGaps.size
    ? [...groupGaps].map(([reason, names]) => node("li", "", `${reason} ${names.join(", ")}.`))
    : [node("li", "", "All selected rows have verified values.")]));
  byId("report-list").replaceChildren(...state.data.reports.map((report) => {
    const li = node("li");
    li.append(sourceLink(`${report.archived_at ? "Archived NJDOE" : "NJDOE"} ${formatFiscalYears(report.edition)} PDF`, report.url));
    li.append(node("span", "", ` · Version ${report.version} · Retrieved ${report.retrieved_at.slice(0, 10)}`));
    if (report.archived_at) li.append(node("span", "", ` · Captured ${report.archived_at}`));
    for (const warning of report.warnings) li.append(node("p", "", warning));
    return li;
  }));
}

function render() {
  const history = state.view === "history";
  const coverage = state.view === "coverage";
  for (const button of document.querySelectorAll("[data-view]")) button.setAttribute("aria-pressed", String(button.dataset.view === state.view));
  byId("comparison-view").hidden = coverage;
  byId("coverage-view").hidden = !coverage;
  byId("year-filter").hidden = !history;
  byId("flag-filter").hidden = !history;
  byId("direction-filter").hidden = coverage;
  byId("basis-note").textContent = byId("stage").value === "actual"
    ? "Actual expenditure figures come from the NJDOE’s printed “Actual” columns and appear with a reporting lag."
    : "Proposed appropriations are planned amounts. NJDOE labels the budget-year column “Proposed” or, in early editions, “Anticipated.” Actual expenditures use a separate column.";
  if (coverage) renderCoverage();
  else renderComparisons();
}

async function load() {
  const response = await fetch(isSnapshot ? "./history.json" : "/api/history");
  if (!response.ok) throw new Error("Could not read the budget history.");
  state.data = await response.json();
  populate(byId("stage"), Object.entries(state.data.stages));
  populate(byId("category"), [["all", "All categories"], ...state.data.categories.map(({ key, label }) => [key, label])]);
  populate(byId("year"), [["all", "All comparison years"], ...state.data.years.slice(1).reverse().map((fy) => [fy, formatFiscalYears(fy)])]);
  const config = state.data.config;
  byId("threshold-note").textContent = `An increase or decrease is flagged when its absolute change reaches both ${dollars(config.min_dollars)} and ${Number(config.min_percent)}%. The thresholds include the exact boundaries.`;
  byId("app").hidden = false;
  byId("refresh").hidden = isSnapshot;
  if (isSnapshot) byId("coverage-download").href = "./coverage.csv";
  byId("load-error").hidden = true;
  status();
  render();
}

async function refreshSources() {
  state.refreshPending = true;
  byId("refresh").disabled = true;
  status();
  let warning = "";
  try {
    const response = await fetch("/api/refresh", { method: "POST", headers: { "X-NJ-PFO-Refresh": "1" } });
    if (!response.ok) warning = (await response.json()).error;
  } catch {
    warning = "The refresh request did not complete.";
  } finally {
    state.refreshPending = false;
    byId("refresh").disabled = false;
  }
  try {
    await load();
  } catch {
    warning = "The local monitor server could not be reached.";
    byId("status").textContent = "Could not read the current update status.";
  }
  if (warning) {
    byId("load-error").textContent = warning;
    byId("load-error").hidden = false;
  }
}

async function recordPageVisit() {
  const endpoint = document.body.dataset.visitEndpoint;
  if (!endpoint || navigator.globalPrivacyControl || !window.crypto?.randomUUID) return;
  const navigation = performance.getEntriesByType("navigation")[0];
  if (navigation?.type === "reload") return;
  const id = crypto.randomUUID();
  const marker = "nj-pfo-education-pilot:visited";

  async function submit() {
    let first = false;
    try {
      first = localStorage.getItem(marker) === null;
    } catch {
      // Storage may be disabled. This page load can still count as a visit.
    }
    for (let attempt = 0; attempt < 2; attempt += 1) {
      let response;
      try {
        response = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id, first }),
          credentials: "omit",
          referrerPolicy: "no-referrer",
          keepalive: true,
          signal: AbortSignal.timeout(4000),
        });
      } catch {
        continue;
      }
      if (response.ok) {
        if (first) localStorage.setItem(marker, "1");
        return;
      }
      if (response.status !== 503) return;
    }
  }

  if (navigator.locks) await navigator.locks.request(marker, submit);
  else await submit();
}

for (const button of document.querySelectorAll("[data-view]")) {
  button.addEventListener("click", () => {
    state.view = button.dataset.view;
    render();
  });
}
for (const id of ["stage", "category", "direction", "year", "all-comparisons"]) {
  byId(id).addEventListener("change", render);
}
if (!isSnapshot) byId("refresh").addEventListener("click", refreshSources);
new ResizeObserver(drawTrend).observe(byId("trend-chart"));
load().then(() => {
  recordPageVisit().catch(() => {});
}).catch(() => {
  byId("status").textContent = "Budget history unavailable.";
  byId("load-error").textContent = isSnapshot
    ? "The published budget snapshot could not be loaded. Reload this page to try again."
    : "Start the local monitor server and run a source refresh using the run guide.";
  byId("load-error").hidden = false;
});
