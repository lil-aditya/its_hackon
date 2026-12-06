/* Plumbline UI. Untrusted strings (model output, document text) are only ever set via textContent. */
"use strict";

// ---------------------------------------------------------------- helpers
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.setAttribute("style", v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

const ICONS = {
  check: '<path d="M3 8.5l3.2 3L13 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
  x: '<path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  alert: '<path d="M8 2.5l6 11H2z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M8 6.5v3.2M8 11.6v.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  q: '<circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M6.3 6.3a1.8 1.8 0 113 1.4c-.7.4-1.3.8-1.3 1.6M8 11.4v.2" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
  plusminus: '<path d="M8 2.5v6M5 5.5h6M5 12h6" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  octagon: '<path d="M5.5 1.8h5l3.7 3.7v5l-3.7 3.7h-5L1.8 10.5v-5z" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M8 4.8v3.6M8 10.8v.2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>',
  dash: '<path d="M4 8h8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  doc: '<path d="M4 1.8h5.2L12.5 5v9.2h-8.5z" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M9 1.8V5h3.3" fill="none" stroke="currentColor" stroke-width="1.4"/>',
  user: '<circle cx="8" cy="5.3" r="2.6" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M3 14c.6-2.6 2.6-4 5-4s4.4 1.4 5 4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
  arrow: '<path d="M2.5 8h10M9 4.5L12.5 8 9 11.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  cpu: '<rect x="4" y="4" width="8" height="8" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M6.5 1.8v2M9.5 1.8v2M6.5 12.2v2M9.5 12.2v2M1.8 6.5h2M1.8 9.5h2M12.2 6.5h2M12.2 9.5h2" stroke="currentColor" stroke-width="1.3"/>',
};
function icon(name) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 16 16");
  s.setAttribute("aria-hidden", "true");
  s.innerHTML = ICONS[name]; // constant, trusted markup
  return s;
}

const money = (v, cur = "USD") => {
  if (v == null) return "n/a";
  const int = Math.abs(v - Math.round(v)) < 0.005;
  const code = /^[A-Z]{3}$/.test(cur) ? cur : "USD";
  return new Intl.NumberFormat(code === "INR" ? "en-IN" : "en-US", { style: "currency", currency: code,
    minimumFractionDigits: int ? 0 : 2, maximumFractionDigits: int ? 0 : 2 }).format(v);
};
const trim = (x, d) => x.toFixed(d).replace(/\.?0+$/, "");
const compactMoney = (v, cur = "USD") => {
  if (cur === "INR") return "₹" + (Math.abs(v) >= 1e7 ? trim(v / 1e7, 2) + " Cr" : Math.abs(v) >= 1e5 ? trim(v / 1e5, 1) + " L" : v.toFixed(0));
  const sym = cur === "USD" ? "$" : cur + " ";
  return sym + (Math.abs(v) >= 1e6 ? trim(v / 1e6, 2) + "M" : Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(0) + "K" : v.toFixed(0));
};
const pct = (v) => `${Math.round(v * 100)}%`;
const fmtDate = (s) => s ? new Date(s + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "n/a";
const titleCase = (s) => (s || "").replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

// status chips: color + icon + label, never color alone
const SEVERITY = {
  critical: ["s-crit", "octagon", "Critical"], major: ["s-serious", "alert", "Major"],
  minor: ["s-warn", "alert", "Minor"], info: ["s-neutral", "dash", "Info"],
};
const COVERAGE = {
  included: ["s-good", "check", "Included"], included_with_conditions: ["s-warn", "alert", "Conditional"],
  excluded: ["s-crit", "x", "Excluded"], not_addressed: ["s-serious", "q", "Not addressed"],
  alternate: ["s-info", "plusminus", "Alternate"], allowance: ["s-info", "plusminus", "Allowance"],
};
const COMPLIANCE = {
  complies: ["s-good", "check", "Complies"], deviates: ["s-crit", "x", "Deviates"], missing: ["s-serious", "q", "Missing"],
  needs_review: ["s-warn", "user", "Needs review"], not_applicable: ["s-neutral", "dash", "N/A"],
};
const RISK = {
  critical: ["s-crit", "octagon", "Critical"], high: ["s-serious", "alert", "High"], medium: ["s-warn", "alert", "Medium"],
  low: ["s-good", "check", "Low"], unknown: ["s-neutral", "q", "Unknown"],
};
const STATUS_COLOR = { "s-crit": "var(--crit)", "s-serious": "var(--serious)", "s-warn": "var(--warn)", "s-good": "var(--good)", "s-neutral": "var(--line-strong)", "s-info": "var(--accent)" };
function chip(map, key, extra) {
  const [cls, ic, label] = map[key] || ["s-neutral", "dash", titleCase(key)];
  return h("span", { class: `chip ${cls}` }, icon(ic), extra || label);
}

// ---------------------------------------------------------------- citations & evidence drawer
let currentJob = {};
function citeChip(c, jobId, compact = false) {
  if (!c) return null;
  const short = c.file.length > 26 ? c.file.slice(0, 23) + "…" : c.file;
  const el = h("button", { class: "cite" + (c.verified ? "" : " unverified") + (compact ? " compact" : ""),
    title: `${c.file} · ${c.locator}\n${c.verified ? "Verified quote" : "NOT verified"}: ${c.quote}` },
    icon(c.verified ? "check" : "alert"), compact ? c.locator : `${short} · ${c.locator}`);
  el.addEventListener("click", (e) => { e.stopPropagation(); openEvidence(c, jobId); });
  return el;
}
const cites = (list, jobId) => (list || []).filter(Boolean).map((c) => citeChip(c, jobId));

async function openEvidence(c, jobId) {
  const drawer = $("#drawer"), content = $("#drawer-content");
  $("#drawer-title").textContent = `${c.file} · ${c.locator}`;
  const badge = $("#drawer-badge");
  badge.replaceChildren(c.verified
    ? h("span", { class: "chip s-good", style: "margin-top:6px" }, icon("check"), `Quote verified in source (match ${Math.round(c.match_score)})`)
    : h("span", { class: "chip s-crit", style: "margin-top:6px" }, icon("alert"), "Quote NOT found in source: treat with caution"));
  content.replaceChildren(...[
    h("div", { class: "small muted" }, "Quoted text"),
    h("div", { class: "quote", text: c.quote || "(no quote)" }),
    c.note ? h("div", { class: "small muted", style: "margin:-6px 0 10px", text: c.note }) : null,
    h("div", { class: "muted small" }, h("span", { class: "spinner" }), " loading source…"),
  ].filter(Boolean)); // replaceChildren would print a null as the text "null"
  drawer.classList.add("open"); $("#scrim").classList.add("open");
  try {
    const src = await (await fetch(`/api/jobs/${jobId}/source?file=${encodeURIComponent(c.file)}&locator=${encodeURIComponent(c.locator)}`)).json();
    const body = [];
    if (src.kind === "pdf" && src.page) {
      body.push(h("img", { alt: `${c.file} page ${src.page}`, src: `/api/jobs/${jobId}/page.png?file=${encodeURIComponent(c.file)}&page=${src.page}&q=${encodeURIComponent(c.quote || "")}` }));
    } else if (src.chunks) {
      for (const ch of src.chunks) body.push(chunkEl(ch, c.quote));
    } else {
      body.push(h("div", { class: "error", text: src.detail || "Source unavailable" }));
    }
    body.push(h("div", { style: "margin-top:10px" }, h("a", { href: `/api/jobs/${jobId}/file?file=${encodeURIComponent(c.file)}`, target: "_blank" }, "Open original file")));
    content.lastChild.replaceWith(h("div", {}, ...body));
  } catch (e) {
    content.lastChild.replaceWith(h("div", { class: "error", text: "Could not load the source: " + e }));
  }
}
function chunkEl(ch, quote) {
  const el = h("div", { class: "chunk" + (ch.is_cited ? " cited" : "") }, h("div", { class: "loc", text: ch.locator }));
  const text = ch.text;
  const q = (quote || "").trim();
  const idx = q ? text.toLowerCase().indexOf(q.toLowerCase()) : -1;
  if (ch.is_cited && idx >= 0) {
    el.append(text.slice(0, idx), h("mark", { text: text.slice(idx, idx + q.length) }), text.slice(idx + q.length));
  } else el.append(text);
  return el;
}
function closeDrawer() { $("#drawer").classList.remove("open"); $("#scrim").classList.remove("open"); }
$("#drawer-close").addEventListener("click", closeDrawer);
$("#scrim").addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

// ---------------------------------------------------------------- tooltip
const tip = $("#tooltip");
function showTip(e, title, rows) {
  tip.replaceChildren(h("div", { class: "t", text: title }), ...rows.map(([k, v]) => h("div", { class: "r" }, h("span", { class: "muted", text: k }), h("span", { class: "tabular", text: v }))));
  tip.classList.remove("hidden");
  const x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
  const y = Math.min(e.clientY + 14, window.innerHeight - tip.offsetHeight - 8);
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
const hideTip = () => tip.classList.add("hidden");

// ---------------------------------------------------------------- nav, theme, health
function showTab(name) {
  $$("nav.steps button[data-tab]").forEach((x) => x.classList.toggle("active", x.dataset.tab === name));
  $$(".tab").forEach((t) => t.classList.toggle("hidden", t.id !== "tab-" + name));
  if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
  rerenderCharts();
}
$$("nav.steps button[data-tab]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
$("#theme-btn").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme
    ? document.documentElement.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = dark ? "light" : "dark";
  rerenderCharts();
});
fetch("/api/health").then((r) => r.json()).then((hc) => {
  $("#model-text").textContent = hc.key_configured || hc.replay_only
    ? `${hc.model}${hc.free_tier ? " · free tier" : ""}${hc.replay_only ? " · replay" : ""}`
    : "No Gemini key: add GEMINI_API_KEY to .env";
  if (!hc.key_configured && !hc.replay_only) $("#model-pill").classList.add("bad");
  if (hc.replay_only) {
    $("#demo-note .inner").replaceChildren(...[ // replaceChildren would print a null as the text "null"
      h("b", {}, "Demo mode. "), "The bundled samples replay answers saved from a real Gemini run, so they are instant and free.",
      hc.key_configured ? null : " Uploads are off here; to read your own documents, run Plumbline locally with a Gemini API key. ",
      hc.key_configured ? null : h("a", { href: "https://github.com/lil-aditya/its_hackon", target: "_blank", rel: "noopener" }, "Code and setup"),
    ].filter(Boolean));
    $("#demo-note").classList.remove("hidden");
  }
}).catch(() => {});

// ---------------------------------------------------------------- inputs
const files = {};   // tab -> role -> File[]
const samples = {}; // tab -> variant name | "default"
$$(".drop").forEach((zone) => {
  const tab = zone.closest(".tab").id.replace("tab-", "");
  const role = zone.dataset.role, multi = zone.dataset.multi === "1";
  const input = h("input", { type: "file", class: "hidden", multiple: multi });
  zone.append(input);
  const set = (list) => {
    files[tab] = files[tab] || {};
    files[tab][role] = multi ? [...(files[tab][role] || []), ...list] : list.slice(0, 1);
    delete samples[tab]; $(`[data-sample-note="${tab}"]`).textContent = "";
    renderZone(zone, files[tab][role].map((f) => f.name));
  };
  zone.addEventListener("click", () => input.click());
  input.addEventListener("change", () => { set([...input.files]); input.value = ""; });
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("over"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("over"));
  zone.addEventListener("drop", (e) => { e.preventDefault(); zone.classList.remove("over"); set([...e.dataTransfer.files]); });
});
function renderZone(zone, names) { $("ul", zone).replaceChildren(...names.map((n) => h("li", { text: n }))); }

let sampleInfo = null;
fetch("/api/samples").then((r) => r.json()).then((s) => (sampleInfo = s));
$$("[data-sample]").forEach((b) => b.addEventListener("click", () => {
  const tab = b.dataset.sample;
  samples[tab] = b.dataset.variant || "default";
  files[tab] = {};
  const info = sampleInfo && sampleInfo[tab];
  $(`[data-sample-note="${tab}"]`).textContent = info ? `Sample loaded: ${info.title}${b.dataset.variant ? " (" + b.dataset.variant + ")" : ""}` : "Sample loaded";
  if (info) {
    $$(`#tab-${tab} .drop`).forEach((z) => {
      let names = info.files[z.dataset.role] || [];
      if (b.dataset.variant && z.dataset.role === "submittals") names = ["Submittal_A_Northgate_SYN-NG4000.pdf"];
      renderZone(z, Array.isArray(names) ? names : [names]);
    });
    if (tab === "delivery-risk") $("#as-of").value = "2027-06-15";
  }
}));

// ---------------------------------------------------------------- run & poll
$$("[data-run]").forEach((b) => b.addEventListener("click", () => run(b.dataset.run, b)));
let packageSrc = "sample";
let submittalJobs = [];
$$("#package-src button").forEach((b) => b.addEventListener("click", () => {
  packageSrc = b.dataset.src;
  $$("#package-src button").forEach((x) => x.classList.toggle("on", x === b));
  const have = ["bid-leveling", "compliance", "delivery-risk"].filter((t) => currentJob[t]).length;
  $("#package-note").textContent = packageSrc === "sample"
    ? "Runs all three specialists on the sample: 5 bids + RFQ, 2 submittals, schedule + 7 POs."
    : `Cross-checks the reports you ran in tabs 01–03: ${have} of 3 ready${submittalJobs.length > 1 ? `, ${submittalJobs.length} submittal reviews` : ""}.`;
}));

async function run(tab, btn) {
  const fd = new FormData();
  const f = files[tab] || {};
  if (tab === "package") {
    if (packageSrc === "sample") fd.append("sample", "default");
    else {
      if (!currentJob["bid-leveling"]) return flash(tab, "Run 01 Bid leveling first, or cross-check the Project Alpha sample.");
      fd.append("bid_job", currentJob["bid-leveling"].id);
      fd.append("submittal_jobs", submittalJobs.join(","));
      if (currentJob["delivery-risk"]) fd.append("delivery_job", currentJob["delivery-risk"].id);
    }
  } else if (samples[tab]) fd.append("sample", samples[tab] === "default" ? "default" : samples[tab]);
  else {
    for (const [role, list] of Object.entries(f)) for (const file of list) fd.append(role, file);
    if (!Object.keys(f).length) return flash(tab, "Add files or load the sample first.");
  }
  if (tab === "delivery-risk" && $("#as-of").value) fd.append("as_of", $("#as-of").value);
  btn.disabled = true;
  const status = $(`[data-status="${tab}"]`), results = $(`[data-results="${tab}"]`);
  results.replaceChildren();
  const log = h("div", { class: "progress" });
  status.replaceChildren(h("div", { class: "card" }, h("h2", {}, h("span", { class: "spinner" }), " Working…"), log));
  try {
    const resp = await fetch(`/api/jobs/${tab}`, { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || data.error || resp.statusText);
    const jobId = data.job_id;
    for (;;) {
      await new Promise((r) => setTimeout(r, 900));
      const j = await (await fetch(`/api/jobs/${jobId}`)).json();
      log.textContent = j.steps.join("\n");
      log.scrollTop = log.scrollHeight;
      if (j.status === "done") {
        status.replaceChildren(stepsCard(j.steps));
        currentJob[tab] = { id: jobId, result: j.result };
        if (tab === "compliance") submittalJobs = [...submittalJobs.filter((x) => x !== jobId), jobId].slice(-3);
        RENDER[tab](j.result, jobId, results);
        break;
      }
      if (j.status === "error") {
        status.replaceChildren(h("div", { class: "card" }, h("div", { class: "error", text: j.error }), j.steps.length ? h("div", { class: "progress", style: "margin-top:10px", text: j.steps.join("\n") }) : null));
        break;
      }
    }
  } catch (e) {
    status.replaceChildren(h("div", { class: "card" }, h("div", { class: "error", text: String(e.message || e) })));
  } finally { btn.disabled = false; }
}
function flash(tab, msg) { $(`[data-status="${tab}"]`).replaceChildren(h("div", { class: "card tight error", text: msg })); }
function stepsCard(steps) {
  return h("details", { class: "card tight log" }, h("summary", {}, `Agent log: ${steps.length} steps, each one recorded`), h("div", { class: "progress", style: "margin-top:10px", text: steps.join("\n") }));
}
function runInfo(run, result) {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  return h("div", { class: "card tight" },
    h("div", { class: "runinfo" },
      h("span", {}, "model ", h("b", { text: run.models.map((m) => m.model).join(", ") || "none (code only)" })),
      h("span", {}, "calls ", h("b", { text: `${run.llm_calls}` }), run.cache_hits ? ` (${run.cache_hits} replayed)` : ""),
      h("span", {}, "tokens ", h("b", { text: `${(run.input_tokens / 1000).toFixed(1)}K in / ${(run.output_tokens / 1000).toFixed(1)}K out` })),
      h("span", { title: run.cost_note }, "est. cost ", h("b", { text: `$${run.est_cost_usd.toFixed(4)}` })),
      h("span", {}, "time ", h("b", { text: `${run.latency_s.toFixed(1)} s` })),
      h("span", {}, h("a", { href: URL.createObjectURL(blob), download: `${run.specialist}_${run.run_id}.json` }, "Download JSON")),
    ),
    h("div", { class: "small muted", style: "margin-top:4px", text: run.cost_note }));
}
function humanBanner(hr) {
  if (!hr) return null;
  return hr.required
    ? h("div", { class: "banner s-warn" }, icon("user"), h("div", {}, h("b", {}, "Human review required before acting"), h("ul", {}, ...hr.reasons.map((r) => h("li", { text: r })))))
    : h("div", { class: "banner s-good" }, icon("check"), h("div", {}, h("b", {}, "No human review triggers"), h("div", { class: "small" }, "Confidence is above threshold and nothing needs a decision.")));
}
function copyBtn(textFn, label = "Copy") {
  const b = h("button", { class: "btn copy" }, label);
  b.addEventListener("click", async () => { await navigator.clipboard.writeText(textFn()); b.textContent = "Copied"; setTimeout(() => (b.textContent = label), 1200); });
  return b;
}

// ---------------------------------------------------------------- charts
const charts = [];
function rerenderCharts() { for (const c of charts) if (c.el.isConnected) c.draw(); }
window.addEventListener("resize", () => { clearTimeout(window.__rz); window.__rz = setTimeout(rerenderCharts, 120); });
const SVG = (tag, attrs = {}) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); return e; };
function niceTicks(lo, hi, n = 5) {
  const span = hi - lo, step0 = span / n, mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) || mag * 10;
  const start = Math.floor(lo / step) * step, out = [];
  for (let v = start; v <= hi + step * 0.5; v += step) out.push(v);
  return out;
}

function dumbbellChart(bids, recId, currency, st) {
  const wrap = h("div", { class: "chart" });
  const chart = { el: wrap, draw };
  charts.push(chart);
  const range = Object.fromEntries((st ? st.bids : []).map((s) => [s.bid_id, s]));
  function draw() {
    const W = Math.max(wrap.clientWidth || 800, 520), L = 220, R = 120, rowH = 48, top = 8, axisH = 26;
    const rows = [...bids].sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99));
    const vals = rows.flatMap((b) => [b.base_bid, b.leveled_total, range[b.bid_id]?.low, range[b.bid_id]?.high]).filter((v) => v != null);
    let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.12 || hi * 0.02;
    const ticks = niceTicks(lo - pad, hi + pad); lo = ticks[0]; hi = ticks[ticks.length - 1];
    const x = (v) => L + ((v - lo) / (hi - lo)) * (W - L - R);
    const H = top + rows.length * rowH + axisH;
    const svg = SVG("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": "Base bid and leveled total per vendor" });
    for (const t of ticks) {
      svg.append(SVG("line", { x1: x(t), x2: x(t), y1: top, y2: H - axisH, class: "grid" }));
      const tx = SVG("text", { x: x(t), y: H - 8, "text-anchor": "middle", class: "axis-text" }); tx.textContent = compactMoney(t, currency); svg.append(tx);
    }
    rows.forEach((b, i) => {
      const y = top + i * rowH + rowH / 2;
      const crit = b.findings.some((f) => f.severity === "critical");
      if (b.bid_id === recId) {
        svg.append(SVG("rect", { x: 0, y: y - rowH / 2 + 2, width: W, height: rowH - 4, rx: 3, fill: "var(--rec-tint)" }));
        svg.append(SVG("rect", { x: 0, y: y - rowH / 2 + 2, width: 2, height: rowH - 4, fill: "var(--accent)" }));
      }
      const name = SVG("text", { x: 12, y: y - 3, class: "row-label" }); name.textContent = b.vendor.length > 26 ? b.vendor.slice(0, 25) + "…" : b.vendor; svg.append(name);
      const sub = SVG("text", { x: 12, y: y + 13, class: "row-sub" });
      sub.textContent = b.bid_id === recId ? "Recommended" : crit ? "Set aside: critical issue" : `Rank ${b.rank ?? "–"} on leveled total`;
      if (b.bid_id === recId) sub.setAttribute("style", "fill:var(--accent)");
      svg.append(sub);
      if (b.base_bid == null || b.leveled_total == null) return;
      const rg = range[b.bid_id];
      if (rg && rg.low != null && rg.low !== (rg.high ?? rg.low)) {
        const hiX = rg.high != null ? x(rg.high) : W - R + 30;
        svg.append(SVG("rect", { x: x(rg.low), y: y - 7, width: Math.max(hiX - x(rg.low), 2), height: 14, rx: 7, fill: "var(--range)" }));
      }
      const x1 = x(b.base_bid), x2 = x(b.leveled_total);
      svg.append(SVG("line", { x1, x2, y1: y, y2: y, stroke: "var(--line-strong)", "stroke-width": 2, "stroke-linecap": "round" }));
      svg.append(SVG("circle", { cx: x1, cy: y, r: 5.5, fill: "var(--series-1)", stroke: "var(--mark-ring)", "stroke-width": 2 }));
      svg.append(SVG("circle", { cx: x2, cy: y, r: 5.5, fill: "var(--series-2)", stroke: "var(--mark-ring)", "stroke-width": 2 }));
      const right = x2 >= x1;
      const lab = SVG("text", { x: right ? Math.max(x1, x2) + 10 : Math.min(x1, x2) - 10, y: y + 4, "text-anchor": right ? "start" : "end", class: "val" });
      lab.textContent = money(b.leveled_total, currency) + (b.leveled_total_complete ? "" : "+"); svg.append(lab);
      const hit = SVG("rect", { x: 0, y: y - rowH / 2, width: W, height: rowH, fill: "transparent" });
      hit.addEventListener("mousemove", (e) => showTip(e, b.vendor, [
        ["Base bid", money(b.base_bid, currency)],
        ...b.adjustments.filter((a) => a.amount != null).map((a) => [`${a.scope_id || "Arithmetic"} ${a.kind.replace(/_/g, " ")}`, "+" + money(a.amount, currency)]),
        ...b.adjustments.filter((a) => a.amount == null).map((a) => [`${a.scope_id} unpriced gap`, "estimator input"]),
        ["Leveled total", money(b.leveled_total, currency) + (b.leveled_total_complete ? "" : " (lower bound)")],
        ...(rg && rg.low != null && rg.low !== rg.high ? [["Range (low to high gap prices)", `${money(rg.low, currency)} to ${rg.high != null ? money(rg.high, currency) : "open"}`]] : []),
      ]));
      hit.addEventListener("mouseleave", hideTip);
      svg.append(hit);
    });
    wrap.replaceChildren(svg);
  }
  requestAnimationFrame(draw);
  return wrap;
}

function timelineChart(items) {
  const wrap = h("div", { class: "chart" });
  charts.push({ el: wrap, draw });
  function draw() {
    const W = Math.max(wrap.clientWidth || 800, 560), L = 250, R = 30, rowH = 40, top = 6, axisH = 26;
    const day = 864e5, d = (s) => (s ? new Date(s + "T00:00:00").getTime() : null);
    const all = items.flatMap((i) => [i.required_on_site, i.promised_delivery, i.expected_delivery_p50, i.expected_delivery_p90].map(d)).filter(Boolean);
    let lo = Math.min(...all) - 10 * day, hi = Math.max(...all) + 10 * day;
    const x = (t) => L + ((t - lo) / (hi - lo)) * (W - L - R);
    const H = top + items.length * rowH + axisH;
    const svg = SVG("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": "Need date versus expected delivery range per item" });
    const start = new Date(lo); start.setDate(1);
    for (let t = new Date(start); t.getTime() <= hi; t.setMonth(t.getMonth() + 1)) {
      const tt = t.getTime(); if (tt < lo) continue;
      svg.append(SVG("line", { x1: x(tt), x2: x(tt), y1: top, y2: H - axisH, class: "grid" }));
      const tx = SVG("text", { x: x(tt), y: H - 8, "text-anchor": "middle", class: "axis-text" });
      tx.textContent = t.toLocaleDateString("en-US", { month: "short", year: t.getMonth() === 0 ? "2-digit" : undefined }); svg.append(tx);
    }
    items.forEach((it, i) => {
      const y = top + i * rowH + rowH / 2;
      const [cls, , label] = RISK[it.risk_level] || RISK.unknown;
      const color = STATUS_COLOR[cls];
      const name = SVG("text", { x: 8, y: y - 2, class: "row-label" });
      name.textContent = (it.description.length > 32 ? it.description.slice(0, 31) + "…" : it.description); svg.append(name);
      const sub = SVG("text", { x: 8, y: y + 13, class: "row-sub" }); sub.textContent = `${label} risk · ${it.po_ref || it.item_id}`; svg.append(sub);
      const need = d(it.required_on_site), p50 = d(it.expected_delivery_p50), p90 = d(it.expected_delivery_p90), prom = d(it.promised_delivery);
      if (p50 && p90) svg.append(SVG("line", { x1: x(p50), x2: x(p90), y1: y, y2: y, stroke: color, "stroke-width": 3, "stroke-linecap": "round" }));
      if (prom && prom !== p50) svg.append(SVG("circle", { cx: x(prom), cy: y, r: 4.5, fill: "var(--surface)", stroke: "var(--ink-3)", "stroke-width": 1.6 }));
      if (p50) svg.append(SVG("circle", { cx: x(p50), cy: y, r: 5.5, fill: color, stroke: "var(--mark-ring)", "stroke-width": 2 }));
      if (p90 && p90 !== p50) svg.append(SVG("circle", { cx: x(p90), cy: y, r: 3.5, fill: color, stroke: "var(--mark-ring)", "stroke-width": 1.5 }));
      if (need) svg.append(SVG("path", { d: `M${x(need)} ${y - 9} l5 9 l-5 9 l-5 -9 z`, fill: "var(--ink)" }));
      const hit = SVG("rect", { x: 0, y: y - rowH / 2, width: W, height: rowH, fill: "transparent" });
      hit.addEventListener("mousemove", (e) => showTip(e, it.description, [
        ["Needed on site", fmtDate(it.required_on_site)], ["Promised", fmtDate(it.promised_delivery)],
        ["Expected p50", fmtDate(it.expected_delivery_p50)], ["Expected p90", fmtDate(it.expected_delivery_p90)],
        ["Float", it.float_days == null ? "n/a" : `${it.float_days} days`], ["Project delay p50 / p90", `${it.project_delay_days_p50} / ${it.project_delay_days_p90} days`],
      ]));
      hit.addEventListener("mouseleave", hideTip);
      svg.append(hit);
    });
    wrap.replaceChildren(svg);
  }
  requestAnimationFrame(draw);
  return wrap;
}

// ---------------------------------------------------------------- bid leveling
function renderBidLeveling(r, jobId, root) {
  const cur = r.currency;
  const rec = r.recommendation;
  const recBid = r.bids.find((b) => b.bid_id === rec.recommended_bid_id);
  const lowestBase = [...r.bids].filter((b) => b.base_bid != null).sort((a, b) => a.base_bid - b.base_bid)[0];
  const runner = r.bids.find((b) => b.bid_id === rec.runner_up_bid_id);

  const hero = h("div", { class: "card" }, h("div", { class: "hero" },
    h("div", {},
      h("div", { class: "label" }, "Recommended award"),
      h("div", { class: "vendor", text: rec.recommended_vendor || "No award recommended yet" }),
      recBid ? h("div", { class: "figure", text: money(recBid.leveled_total, cur) }) : null,
      recBid ? h("div", { class: "sub" }, "Leveled total: every bid priced on the same scope") : null,
      recBid ? h("dl", { class: "kv" },
        h("dt", {}, "Base bid"), h("dd", { class: "tabular" }, money(recBid.base_bid, cur), " ", recBid.base_bid_citation ? citeChip(recBid.base_bid_citation, jobId, true) : null),
        runner && rec.margin_to_runner_up_pct != null ? h("dt", {}, "Margin") : null,
        runner && rec.margin_to_runner_up_pct != null ? h("dd", { class: "tabular", text: `${money(runner.leveled_total - recBid.leveled_total, cur)} (${rec.margin_to_runner_up_pct.toFixed(2)}%) below ${runner.vendor}` }) : null,
        lowestBase && lowestBase.bid_id !== recBid.bid_id ? h("dt", {}, "Lowest bid") : null,
        lowestBase && lowestBase.bid_id !== recBid.bid_id ? h("dd", { class: "tabular", text: `${lowestBase.vendor} at ${money(lowestBase.base_bid, cur)}, but ${money(lowestBase.leveled_total, cur)} once its gaps are priced` }) : null,
        h("dt", {}, "Confidence"), h("dd", {}, h("span", { class: "tabular", text: pct(rec.confidence) }), h("div", { class: "meter" }, h("div", { style: `width:${pct(rec.confidence)}` })))) : null,
      humanBanner(rec.human_review)),
    h("div", {},
      h("h3", {}, "Why"), h("ul", { class: "clean" }, ...rec.rationale.map((t) => h("li", { text: t }))),
      rec.conditions_before_award.length ? h("h3", { style: "margin-top:16px" }, "Resolve before award") : null,
      h("ul", { class: "checklist" }, ...rec.conditions_before_award.map((t) => h("li", { text: t }))))));

  const st = r.stress_test;
  const chartCard = h("div", { class: "card" },
    h("div", { class: "section-head" }, h("h2", {}, "Base bid vs leveled total")),
    h("div", { class: "legend" },
      h("span", { class: "k" }, h("span", { class: "sw", style: "background:var(--series-1)" }), "Base bid as submitted"),
      h("span", { class: "k" }, h("span", { class: "sw", style: "background:var(--series-2)" }), "Leveled total: gaps priced, alternates added"),
      st ? h("span", { class: "k" }, h("span", { class: "band" }), "Range if the estimated gap prices are low or high") : null),
    dumbbellChart(r.bids, rec.recommended_bid_id, cur, st),
    h("div", { class: "small muted", style: "margin-top:8px" }, "Hover a row for the adjustments. A + means a gap could not be priced, so the total is a lower bound."));

  root.replaceChildren(hero, chartCard, st ? stressCard(r, jobId) : null, matrixCard(r, jobId), vendorCards(r, jobId), runInfo(r.run, r));
}

// ---------------------------------------------------------------- award stress test
const CHECK_ICON = { true: ["s-good", "check"], false: ["s-crit", "x"], null: ["s-warn", "q"] };
function checksList(st) {
  return h("ul", { class: "checks" }, ...st.checks.map((c) => {
    const [cls, ic] = CHECK_ICON[String(c.holds)];
    return h("li", {}, h("span", { class: `ic ${cls}` }, icon(ic)), h("div", { text: c.text }));
  }));
}
function stressVerdictChip(st) {
  return st.holds_across_gap_prices === true ? h("span", { class: "chip s-good" }, icon("check"), "Holds")
    : st.holds_across_gap_prices === false ? h("span", { class: "chip s-crit" }, icon("x"), "Can flip")
    : h("span", { class: "chip s-warn" }, icon("q"), "Not testable");
}
function stressCard(r, jobId) {
  const st = r.stress_test, cur = r.currency;
  const recId = r.recommendation.recommended_bid_id;
  const state = { gaps: "mid", arith: "line", rate: 0, critical: false };
  const anyArith = st.bids.some((b) => b.components.some((c) => c.kind === "arithmetic_correction"));
  const anyAdvance = st.bids.some((b) => b.advance_amount);
  const depositCheck = st.checks.find((c) => c.kind === "deposit_cost");
  const out = h("div", {});

  function totals() {
    return st.bids.map((b) => {
      if (b.base_bid == null) return { b, total: null, open: true };
      let t = b.base_bid;
      for (const c of b.components) {
        if (c.kind === "arithmetic_correction") t += state.arith === "line" ? c.mid : 0;
        else if (c.kind === "plug_missing_scope") t += c[state.gaps];
        else t += c.mid;
      }
      const carry = b.advance_amount && b.advance_weeks ? b.advance_amount * (state.rate / 100) * b.advance_weeks / 52 : 0;
      return { b, total: t + carry, carry, open: b.high == null };
    });
  }
  function draw() {
    const rows = totals().filter((x) => x.total != null && (state.critical || x.b.eligible)).sort((a, b) => a.total - b.total);
    const win = rows[0];
    const recName = r.recommendation.recommended_vendor;
    const same = win && win.b.bid_id === recId;
    out.replaceChildren(
      h("div", { class: "table-wrap" }, h("table", { class: "scen-table" },
        h("thead", {}, h("tr", {}, h("th", {}, "#"), h("th", {}, "Vendor"), h("th", { class: "num" }, "Total under these assumptions"), h("th", { class: "num" }, "vs lowest"), anyAdvance ? h("th", { class: "num" }, "Deposit cost") : null)),
        h("tbody", {}, ...rows.map((x, i) => h("tr", { class: i === 0 ? "win" : "" },
          h("td", { class: "tabular", text: String(i + 1) }),
          h("td", {}, x.b.vendor, " ", x.b.bid_id === recId ? h("span", { class: "rec-badge" }, "Recommended") : null, !x.b.eligible ? h("span", { class: "chip s-crit", style: "margin-left:6px" }, icon("octagon"), "critical issue") : null),
          h("td", { class: "num", text: money(Math.round(x.total), cur) + (x.open ? " +" : "") }),
          h("td", { class: "num muted", text: i === 0 ? "lowest" : "+" + money(Math.round(x.total - win.total), cur) }),
          anyAdvance ? h("td", { class: "num muted", text: x.carry ? money(Math.round(x.carry), cur) : "–" }) : null))))),
      h("div", { class: "flipnote" }, same
        ? h("span", {}, h("span", { class: "chip s-good" }, icon("check"), "Award unchanged"), ` ${recName} is still lowest, by ${rows[1] ? money(Math.round(rows[1].total - win.total), cur) : "n/a"}.`)
        : win ? h("span", {}, h("span", { class: "chip s-crit" }, icon("x"), "Award flips"), ` Under these assumptions ${win.b.vendor} is lowest, not ${recName}.`) : null));
  }

  const segCtl = (label, key, opts) => {
    const seg = h("div", { class: "seg", role: "group", "aria-label": label }, ...opts.map(([v, t]) => {
      const b = h("button", { class: state[key] === v ? "on" : "" }, t);
      b.addEventListener("click", () => { state[key] = v; $$("button", seg).forEach((x) => x.classList.toggle("on", x === b)); draw(); });
      return b;
    }));
    return h("div", { class: "ctl" }, h("div", { class: "lab" }, label), seg);
  };
  const rateVal = h("b", { text: "0%" });
  const slider = h("input", { type: "range", min: 0, max: 15, step: 0.5, value: 0, "aria-label": "Cost of money, percent per year" });
  slider.addEventListener("input", () => { state.rate = +slider.value; rateVal.textContent = `${slider.value}%`; draw(); });
  const crit = h("input", { type: "checkbox" });
  crit.addEventListener("change", () => { state.critical = crit.checked; draw(); });

  draw();
  return h("div", { class: "card" },
    h("div", { class: "section-head" }, h("h2", {}, "Award stress test"), stressVerdictChip(st),
      h("span", { class: "aside small muted" }, "Computed by code from the numbers above. No model involved.")),
    h("div", { class: "verdict-line" }, h("div", {}, h("div", { class: "v", text: st.verdict }),
      h("div", { class: "small muted" }, "Leveling had to estimate some numbers. This re-runs the award with each estimate at its extremes: the recommended bid at its worst case, every rival at its best."))),
    checksList(st),
    h("div", { class: "whatif" },
      h("div", {},
        h("h3", { style: "margin-bottom:12px" }, "What if"),
        segCtl("Price the gaps at", "gaps", [["low", "Lowest bid"], ["mid", "Median"], ["high", "Highest bid"]]),
        anyArith ? segCtl("Arithmetic errors: which figure governs", "arith", [["line", "Line items"], ["stated", "Stated total"]]) : null,
        anyAdvance ? h("div", { class: "ctl" }, h("div", { class: "lab" }, "Your cost of money (deposits)", rateVal), slider,
          depositCheck ? h("div", { class: "small muted", style: "margin-top:4px" }, `Break-even: ${depositCheck.value.toFixed(1)}% a year`) : null) : null,
        h("label", { class: "toggle" }, crit, "Include bids set aside for critical issues")),
      out));
}

function matrixCard(r, jobId) {
  const cur = r.currency, bids = [...r.bids].sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99));
  const recId = r.recommendation.recommended_bid_id;
  const head = h("tr", {}, h("th", {}, "Scope item"), ...bids.map((b) => h("th", { class: b.bid_id === recId ? "reccol" : "" }, b.vendor, b.bid_id === recId ? h("div", { style: "margin-top:3px" }, h("span", { class: "rec-badge" }, "Recommended")) : null)));
  const rows = r.scope.map((s) => h("tr", {},
    h("td", {}, h("div", { class: "scope-id" }, s.scope_id, " ", s.citation ? citeChip(s.citation, jobId, true) : null), h("div", { text: s.description })),
    ...bids.map((b) => {
      const cv = b.coverage.find((c) => c.scope_id === s.scope_id);
      const adj = b.adjustments.find((a) => a.scope_id === s.scope_id);
      if (!cv) return h("td", {}, "–");
      const cell = h("div", { class: "cell", title: cv.note },
        chip(COVERAGE, cv.status),
        cv.price != null ? h("span", { class: "tabular small", text: money(cv.price, cur) }) : null,
        adj ? h("span", { class: "plug", text: adj.amount != null ? `+${money(adj.amount, cur)} ${adj.kind === "add_alternate" ? "alternate" : "plug"}` : "unpriced gap" }) : null);
      cell.addEventListener("click", () => cv.citations.length ? openEvidence(cv.citations[0], jobId) : null);
      return h("td", { class: b.bid_id === recId ? "reccol" : "" }, cell);
    })));
  const foot = (label, fn) => h("tr", { class: "foot" }, h("td", { text: label }), ...bids.map((b) => h("td", { class: "num" + (b.bid_id === recId ? " reccol" : "") }, fn(b))));
  const tbl = h("table", {}, h("thead", {}, head), h("tbody", {}, ...rows,
    foot("Base bid", (b) => h("span", {}, money(b.base_bid, cur), " ", b.base_bid_citation ? citeChip(b.base_bid_citation, jobId, true) : null)),
    foot("Leveling adjustments", (b) => money(b.adjustments.reduce((s, a) => s + (a.amount || 0), 0), cur)),
    foot("Leveled total", (b) => money(b.leveled_total, cur) + (b.leveled_total_complete ? "" : " +")),
    foot("Lead time", (b) => b.lead_time_weeks_max != null ? h("span", {}, `${b.lead_time_weeks_min ?? b.lead_time_weeks_max}–${b.lead_time_weeks_max} wk `, citeChip(b.lead_time_citation, jobId, true)) : "n/a"),
    foot("Numbers & quotes verified", (b) => pct(b.verification.quotes_total + b.verification.numbers_total ? (b.verification.quotes_verified + b.verification.numbers_verified) / (b.verification.quotes_total + b.verification.numbers_total) : 1)),
  ));
  tbl.classList.add("matrix");
  return h("div", { class: "card" }, h("div", { class: "section-head" }, h("h2", {}, "Leveling matrix"),
    h("span", { class: "aside small muted" }, "Click any cell for the exact text in the bid. Gaps are priced at the median of the other bids' own prices.")),
    h("div", { class: "table-wrap" }, tbl));
}

function vendorCards(r, jobId) {
  const cur = r.currency;
  const recId = r.recommendation.recommended_bid_id;
  const sevOrder = { critical: 0, major: 1, minor: 2, info: 3 };
  const cards = [...r.bids].sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99)).map((b) => {
    const counts = ["critical", "major", "minor"].map((s) => [s, b.findings.filter((f) => f.severity === s).length]).filter(([, n]) => n);
    const qs = b.clarification_questions || [];
    return h("details", { class: "vendor", open: b.bid_id === recId },
      h("summary", {}, h("span", { class: "name" }, b.vendor, b.bid_id === recId ? h("span", { class: "rec-badge", style: "margin-left:10px" }, "Recommended") : null),
        ...counts.map(([s, n]) => chip(SEVERITY, s, `${n} ${SEVERITY[s][2].toLowerCase()}`)),
        h("span", { class: "tabular muted small", text: `${money(b.leveled_total, cur)} leveled` }),
        h("span", { class: "muted small", text: `confidence ${pct(b.confidence)}` })),
      h("div", { class: "body" },
        h("h3", { style: "margin-top:12px" }, "Findings"),
        b.findings.length ? h("div", {}, ...[...b.findings].sort((x, y) => sevOrder[x.severity] - sevOrder[y.severity]).map((f) =>
          h("div", { class: "finding" }, h("div", {}, chip(SEVERITY, f.severity)),
            h("div", {}, h("div", { class: "title", text: f.title }), h("div", { class: "muted", text: f.detail }), h("div", {}, ...cites(f.citations, jobId)))))) : h("div", { class: "muted small" }, "No findings."),
        b.adjustments.length ? h("h3", { style: "margin-top:12px" }, "Leveling adjustments") : null,
        b.adjustments.length ? h("ul", { class: "clean small" }, ...b.adjustments.map((a) => h("li", {}, h("b", { text: a.amount != null ? `+${money(a.amount, cur)} ` : "Unpriced: " }), a.basis, " ", ...cites(a.citations.slice(0, 3), jobId)))) : null,
        b.exclusions.length ? h("h3", { style: "margin-top:12px" }, "Exclusions & qualifications as written") : null,
        b.exclusions.length ? h("ul", { class: "clean small" }, ...b.exclusions.map((e) => h("li", {}, e.text, " ", citeChip(e.citation, jobId)))) : null,
        qs.length ? h("div", { style: "margin-top:12px;display:flex;align-items:center;gap:10px" }, h("h3", { style: "margin:0" }, "Clarifications to send"),
          copyBtn(() => `Re: ${r.package}\n\nPlease confirm the following:\n` + qs.map((q, i) => `${i + 1}. ${q}`).join("\n"), "Copy as email")) : null,
        qs.length ? h("ol", { class: "small", style: "margin:6px 0 0;padding-left:20px" }, ...qs.map((q) => h("li", { text: q }))) : null));
  });
  return h("div", { class: "card" }, h("div", { class: "section-head" }, h("h2", {}, "Bid by bid"), h("span", { class: "aside small muted" }, "Findings, adjustments and the questions to send each vendor")), ...cards);
}

// ---------------------------------------------------------------- compliance
function renderCompliance(r, jobId, root) {
  const ACTION = {
    no_exceptions_taken: ["s-good", "No exceptions taken"], make_corrections_noted: ["s-warn", "Make corrections noted"],
    revise_and_resubmit: ["s-crit", "Revise and resubmit"], rejected: ["s-crit", "Rejected"],
  };
  const [acls, alabel] = ACTION[r.review_action];
  const order = ["complies", "deviates", "missing", "needs_review", "not_applicable"];
  const total = order.reduce((s, k) => s + (r.counts[k] || 0), 0) || 1;
  const seg = h("div", { class: "segbar", role: "img", "aria-label": order.map((k) => `${COMPLIANCE[k][2]} ${r.counts[k] || 0}`).join(", ") },
    ...order.filter((k) => r.counts[k]).map((k) => h("div", { style: `flex:${r.counts[k]};background:${STATUS_COLOR[COMPLIANCE[k][0]]}`, title: `${COMPLIANCE[k][2]}: ${r.counts[k]}` })));
  const head = h("div", { class: "card" }, h("div", { class: "hero" },
    h("div", {}, h("div", { class: "label" }, "Submittal"), h("div", { class: "vendor", text: r.product }),
      h("div", { class: "sub" }, (r.manufacturer || "") + " · against ", r.spec_section, " ", r.product_citation ? citeChip(r.product_citation, jobId) : null),
      h("div", { style: "margin-top:14px" }, h("span", { class: `stamp ${acls}`, style: "background:none", text: alabel }))),
    h("div", {}, h("div", { class: "label" }, `${total} requirements checked`), seg,
      h("div", { class: "legend" }, ...order.filter((k) => r.counts[k]).map((k) => h("span", { class: "k" }, chip(COMPLIANCE, k, `${COMPLIANCE[k][2]} ${r.counts[k]}`)))),
      h("div", { class: "small muted" }, `Confidence ${pct(r.confidence)}`), h("div", { class: "meter" }, h("div", { style: `width:${pct(r.confidence)}` })),
      humanBanner(r.human_review))));

  const statusRank = { deviates: 0, missing: 1, needs_review: 2, complies: 3, not_applicable: 4 };
  const rows = [...r.results].sort((a, b) => statusRank[a.status] - statusRank[b.status] || a.req_id.localeCompare(b.req_id)).map((x) => h("tr", {},
    h("td", {}, h("div", { class: "scope-id", text: x.spec_ref }), h("div", { style: "font-weight:550", text: x.parameter })),
    h("td", {}, h("div", { text: x.required_value || x.requirement }), x.spec_citation ? citeChip(x.spec_citation, jobId) : null),
    h("td", {}, h("div", { text: x.submitted_value || "–" }), ...cites(x.submittal_citations, jobId)),
    h("td", {}, chip(COMPLIANCE, x.status), h("div", { class: "small muted", style: "margin-top:4px" },
      x.method === "numeric_check" ? h("span", { class: "chip s-info", title: "Decided by code with unit conversion" }, icon("cpu"), "Checked by code") : h("span", { title: "Model judgment" }, "Model judgment"),
      ` · ${pct(x.confidence)}`)),
    h("td", { class: "small muted", text: x.explanation })));
  const table = h("div", { class: "card" }, h("h2", {}, "Requirement by requirement"),
    h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, ...["Spec ref", "Required", "Submitted", "Status", "Why"].map((t) => h("th", { text: t })))), h("tbody", {}, ...rows))));
  const comments = h("div", { class: "card" }, h("div", { style: "display:flex;gap:10px;align-items:center" }, h("h2", { style: "margin:0;flex:1" }, "Draft reviewer comments"),
    copyBtn(() => r.reviewer_comments.map((c, i) => `${i + 1}. ${c}`).join("\n"), "Copy all")),
    r.reviewer_comments.length ? h("ol", { class: "small", style: "padding-left:20px;margin:10px 0 0" }, ...r.reviewer_comments.map((c) => h("li", { text: c, style: "margin:4px 0" }))) : h("div", { class: "muted small" }, "No comments."));
  root.replaceChildren(head, table, comments, runInfo(r.run, r));
}

// ---------------------------------------------------------------- delivery risk
function renderDelivery(r, jobId, root) {
  const delay = (a, b) => (a && b ? Math.round((new Date(a) - new Date(b)) / 864e5) : null);
  const d50 = delay(r.projected_finish_p50, r.baseline_finish), d90 = delay(r.projected_finish_p90, r.baseline_finish);
  const counts = ["critical", "high", "medium", "low", "unknown"].map((k) => [k, r.items.filter((i) => i.risk_level === k).length]).filter(([, n]) => n);
  const stats = h("div", { class: "stats", style: "margin-bottom:16px" },
    h("div", { class: "stat" }, h("div", { class: "label" }, "Baseline substantial completion"), h("div", { class: "value", text: fmtDate(r.baseline_finish) })),
    h("div", { class: "stat" }, h("div", { class: "label" }, "Projected (p50)"), h("div", { class: "value", text: fmtDate(r.projected_finish_p50) }),
      h("div", { class: "delta" }, d50 ? chip(RISK, "critical", `+${d50} days`) : chip(RISK, "low", "On time"))),
    h("div", { class: "stat" }, h("div", { class: "label" }, "Projected (p90)"), h("div", { class: "value", text: fmtDate(r.projected_finish_p90) }),
      h("div", { class: "delta" }, d90 ? chip(RISK, d90 > (d50 || 0) ? "high" : "critical", `+${d90} days`) : chip(RISK, "low", "On time"))),
    h("div", { class: "stat" }, h("div", { class: "label" }, `${r.items.length} PO lines as of ${fmtDate(r.as_of)}`), h("div", { style: "display:flex;gap:6px;flex-wrap:wrap;margin-top:8px" }, ...counts.map(([k, n]) => chip(RISK, k, `${n} ${RISK[k][2].toLowerCase()}`)))));
  const chartCard = h("div", { class: "card" }, h("h2", {}, "When it's needed vs when it's coming"),
    h("div", { class: "legend" },
      h("span", { class: "k" }, h("span", { style: "width:9px;height:9px;background:var(--ink);transform:rotate(45deg);display:inline-block" }), "Needed on site (schedule)"),
      h("span", { class: "k" }, h("span", { class: "sw", style: "background:var(--surface);border:1.6px solid var(--ink-3)" }), "Promised on PO"),
      h("span", { class: "k" }, h("span", { class: "sw", style: "background:var(--ink-2)" }), "Expected p50 → p90 (color = risk level)")),
    timelineChart(r.items));
  const cards = r.items.map((it) => h("details", { class: "vendor", open: it.risk_level === "critical" || it.risk_level === "high" },
    h("summary", {}, chip(RISK, it.risk_level), h("span", { class: "name", text: it.description }),
      h("span", { class: "muted small", text: it.vendor || "" }),
      h("span", { class: "tabular small", text: it.float_days == null ? "float n/a" : `float ${it.float_days} d` }),
      it.project_delay_days_p50 || it.project_delay_days_p90 ? h("span", { class: "tabular small", style: "font-weight:600", text: `delay ${it.project_delay_days_p50}/${it.project_delay_days_p90} d (p50/p90)` }) : null),
    h("div", { class: "body" },
      h("div", { class: "grid3", style: "margin-top:12px" },
        h("div", {}, h("div", { class: "small muted" }, "PO line"), h("div", { text: it.po_ref || it.item_id }), it.po_citation ? citeChip(it.po_citation, jobId) : null),
        h("div", {}, h("div", { class: "small muted" }, "Needed by"), h("div", { text: `${fmtDate(it.required_on_site)} · ${it.linked_activities[0] || "not linked"}` }),
          h("div", { class: "small muted", text: it.link_method === "tag_match" ? "linked by equipment tag" : it.link_method === "model_match" ? `linked by description (confidence ${pct(it.link_confidence)})` : "no link" })),
        h("div", {}, h("div", { class: "small muted" }, "Expected delivery"), h("div", { text: `${fmtDate(it.expected_delivery_p50)} (p50) – ${fmtDate(it.expected_delivery_p90)} (p90)` }),
          h("div", { class: "small muted", text: it.on_critical_path ? "Need activity is on the critical path" : "" }))),
      it.signals.length ? h("h3", { style: "margin-top:12px" }, "Signals") : null,
      h("ul", { class: "clean small" }, ...it.signals.map((s) => h("li", {}, h("b", { text: titleCase(s.kind) + ": " }), s.text, s.slip_days ? ` (${s.slip_days > 0 ? "+" : ""}${s.slip_days} days vs PO)` : "", " ", s.citation ? citeChip(s.citation, jobId) : null))),
      it.recommended_actions.length ? h("h3", { style: "margin-top:12px" }, "Recommended actions") : null,
      h("ul", { class: "checklist small" }, ...it.recommended_actions.map((a) => h("li", { text: a }))))));
  root.replaceChildren(stats, h("div", { class: "card" }, humanBanner(r.human_review)), chartCard, h("div", { class: "card" }, h("h2", {}, "Ranked by impact on completion"), ...cards), runInfo(r.run, r));
}

// ---------------------------------------------------------------- package check
const REVIEW = {
  no_exceptions_taken: ["s-good", "check", "No exceptions taken"], make_corrections_noted: ["s-warn", "alert", "Make corrections noted"],
  revise_and_resubmit: ["s-crit", "x", "Revise and resubmit"], rejected: ["s-crit", "octagon", "Rejected"],
};
function renderPackage(r, jobId, root) {
  const cur = r.currency;
  const LEVEL = { hold: ["s-crit", "Hold award"], conditions: ["s-warn", "Conditional"], ready: ["s-good", "Ready"] };
  const [lcls, ltxt] = LEVEL[r.verdict_level];
  const head = h("div", { class: "card" }, h("div", { class: "verdict" },
    h("span", { class: `stamp ${lcls}`, style: "background:none", text: ltxt }),
    h("div", {},
      h("div", { class: "tagline", text: r.package }),
      h("div", { style: "font-family:var(--display);font-size:26px;font-weight:600;line-height:1.2;margin-top:4px", text: r.verdict }),
      r.human_review.reasons.length ? h("ul", { class: "reasons" }, ...r.human_review.reasons.map((x) => h("li", { text: x }))) : null)));

  const STAGE = { award: ["01", "Award"], submittal: ["02", "Submittal"], delivery: ["03", "Delivery"] };
  const ST = { good: ["s-good", "check", "On track"], warn: ["s-warn", "alert", "Watch"], serious: ["s-serious", "alert", "At risk"],
    crit: ["s-crit", "octagon", "Blocked"], neutral: ["s-neutral", "dash", "No data"] };
  const stageEls = r.stages.map((s) => {
    const [n, name] = STAGE[s.stage], [cls, ic, lab] = ST[s.status];
    return h("div", { class: `stage st-${s.status}` },
      h("div", { class: "head" }, h("span", { class: "tagline" }, `${n} · ${name}`), h("span", { class: `chip ${cls}` }, icon(ic), lab)),
      h("div", { class: "headline", text: s.headline }), h("div", { class: "small muted", text: s.detail }),
      s.citations.length ? h("div", { style: "margin-top:8px" }, ...cites(s.citations, jobId)) : null);
  });
  const arrow = () => h("div", { class: "arrow" }, icon("arrow"));
  const pipeline = h("div", { class: "pipeline" }, stageEls[0], arrow(), stageEls[1], arrow(), stageEls[2]);

  const KIND = { hidden_gap: "Hidden gap", condition_confirmed: "Confirmed", unflagged_deviation: "Not in bid",
    resubmittal_float: "Schedule", alternative: "Alternative", consistent: "Consistent" };
  const findings = h("div", { class: "card" },
    h("div", { class: "section-head" }, h("h2", {}, "What the three reports show together"),
      h("span", { class: "aside small muted", text: `${r.findings.length} cross-document findings · ${r.consistent_links} other spec lines agree with the bid` })),
    ...(r.findings.length ? r.findings.map((f) => h("div", { class: "xfind" },
      h("div", {}, chip(SEVERITY, f.severity), h("div", { class: "kind", text: KIND[f.kind] || f.kind })),
      h("div", {},
        h("div", { class: "title", text: f.title }),
        h("div", { class: "detail", text: f.detail }),
        h("div", { class: "meta" },
          f.linked_by.length ? h("span", {}, "Linked by ", h("span", { class: "terms" }, ...f.linked_by.map((t) => h("span", { text: t })))) : null,
          h("span", {}, ...cites(f.citations, jobId))))))
      : [h("div", { class: "empty" }, r.stages.some((s) => s.status === "neutral")
        ? "Nothing to cross-check yet for the missing stages. Run them in 02 and 03 with documents from the recommended vendor."
        : "No conflicts between the bid, the product data and the delivery.")]));

  const alts = r.alternatives.length ? h("div", { class: "card" },
    h("div", { class: "section-head" }, h("h2", {}, "Other bidders with product data")),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, ...["Vendor", "Leveled total", "vs recommended", "Submittal review", "Deviations"].map((t, i) => h("th", { class: i === 1 || i === 2 || i === 4 ? "num" : "" }, t)))),
      h("tbody", {}, ...r.alternatives.map((a) => h("tr", {},
        h("td", {}, a.vendor, a.eligible ? null : h("span", { class: "chip s-crit", style: "margin-left:6px" }, icon("octagon"), "critical issue")),
        h("td", { class: "num", text: money(a.leveled_total, cur) }),
        h("td", { class: "num", text: a.delta_vs_recommended == null ? "n/a" : `${a.delta_vs_recommended > 0 ? "+" : ""}${money(a.delta_vs_recommended, cur)} (${a.delta_pct.toFixed(1)}%)` }),
        h("td", {}, a.review_action ? chip(REVIEW, a.review_action) : "–"),
        h("td", { class: "num", text: a.deviations == null ? "–" : String(a.deviations) }))))))) : null;

  const st = r.stress_test;
  const stress = st ? h("div", { class: "card" },
    h("div", { class: "section-head" }, h("h2", {}, "Award stress test"), stressVerdictChip(st),
      h("span", { class: "aside small muted" }, "Interactive version in 01 Bid leveling")),
    h("div", { class: "verdict-line" }, h("div", { class: "v", text: st.verdict })), checksList(st)) : null;

  root.replaceChildren(head, pipeline, findings, alts, stress, r.run ? runInfo(r.run, r) : null);
}

const RENDER = { "bid-leveling": renderBidLeveling, compliance: renderCompliance, "delivery-risk": renderDelivery, package: renderPackage };
if (location.hash && $("#tab-" + location.hash.slice(1))) showTab(location.hash.slice(1));
