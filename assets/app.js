/**
 * FlowMind Client-Facing Interactive Portal Script (ES2024+, XSS-safe DOM construction).
 */

function $(id) {
  return document.getElementById(id);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = String(text);
  }
  return node;
}

const GENS = [
  ["Gen 0", "Repository Archaeology & Graph Math", "Mines Git history, intent tags (HACK, WORKAROUND, BUG_FIX), Conway Shannon entropy H, Pielou evenness J, and exponential time-decay firefighting bursts (<=72h). Compiles ASTs into DiGraphs with Tarjan SCCs, Johnson cycles, Brandes betweenness centrality, and PageRank.", "NetworkX authors (Aric Hagberg et al.), Ulrik Brandes, Git"],
  ["Gen 1", "4-Persona Deliberation Council", "Four investigative personas (Dr. Aris Vance, Elena Rostova, Kaelen Cross, Seraphina Locke) debate in three rounds: divergent theses, cross-critique ruling out dead ends, and a data-driven quantitative trade-off matrix.", "Pydantic (Samuel Colvin), MADR 4.0.0"],
  ["Gen 2", "Directives, 4-Phase Agent & 7 Production Gates", "Compiles verdicts into strict TaskDirectiveSpec JSON. Executes in four guarded phases across 7 verification gates: AST syntax, INV-001 import boundary, cycle check, Python production AST checks, ESLint/V8 JS-TS checks, McCabe complexity <= 18, and unittest.", "Pydantic, ESLint, Python AST, OpenSSF"],
  ["Gen 3", "Deterministic Reflex Coach & CAS State Bus", "Evaluates S_health = 0.40(S_rep) + 0.35(S_stag) + 0.25(S_cycle) after every turn with Ruzicka Bigram Jaccard, single-axis guardrails, Kleppmann monotonic CAS fencing tokens, RFC 6902 JSON patches, and atomic CoW snapshot rollback.", "Martin Kleppmann, RFC 6902 authors, Salvatore Sanfilippo, Derek Collison"],
  ["Gen 4+", "Cognitive Brain, Cloudflare Edge & 9-Layer PRR", "Tracks evolution stages and credits repository owners in .flowmind/brain.json, runs across Gemma, Claude, GPT, Gemini, and Cloudflare Workers AI, emits CycloneDX 1.6 SBOMs, and verifies all 9 Production Readiness Review layers.", "noetic-build, Cosmic Souls Of Sovereignty Inc., Cloudflare Workers, OWASP ASVS 5.0.0"]
];

const CREDITS = [
  ["noetic-build", "Repository Maintainer & Publisher", "Hosts FlowMind CI, 9-layer PRR gate, pre-commit secret guard, and Cloudflare edge deployment.", "https://github.com/noetic-build/flowmind", "noetic-build github ci prr"],
  ["Cosmic Souls Of Sovereignty Inc.", "@new-world-arkitech", "Original FlowMind cognitive lineage blueprint, multi-agent dialectic consensus, and attribution ledger.", "flowmind . --repo-owner 'Cosmic Souls'", "sovereignty cognitive brain invariant"],
  ["Martin Kleppmann", "Author, Designing Data-Intensive Applications", "Monotonic CAS fencing tokens preventing split-brain zombie agent writes.", "fencing_token >= max_accepted_token", "distributed consistency state bus"],
  ["NetworkX & Graph Theory", "Aric Hagberg, Dan Schult, Pieter Swart, Ulrik Brandes", "Directed AST call/dependency graphs, Tarjan SCCs, Johnson cycles, Brandes betweenness, and PageRank.", "DiGraph.betweenness_centrality()", "graph dag topology python"],
  ["NATS.io & Redis", "Derek Collison, Salvatore Sanfilippo", "JetStream KV buckets and sub-millisecond atomic CAS coordination patterns.", "FLOWMIND_STATE_BUS_BACKEND=sqlite", "nats redis cas broker"],
  ["Samuel Colvin & Pydantic", "Pydantic v2 Ecosystem", "Strictly typed schemas for archaeology reports, council verdicts, directives, and PRR gates.", "BaseModel + strict gates", "validation types schema"],
  ["RFC 6902 & RFC 9457 Authors", "IETF Standards", "Deterministic JSON Patch atomic state handoffs and Problem Details HTTP error payloads.", "application/problem+json", "json patch ietf rfc"],
  ["OWASP ASVS 5.0.0 & CycloneDX 1.6", "OWASP Foundation", "Risk-calibrated verification controls, secret scanning, and machine-readable SBOM supply-chain inventory.", "flowmind --sbom bom.cdx.json", "security sbom asvs"]
];

const PERSONAS = {
  "Dr. Aris Vance": ["Component topology and bottlenecks", "Analyzes Brandes betweenness centrality, PageRank, Robert Martin instability, and cyclic package dependencies.", "A single tight coupling in your core domain multiplies your blast radius. Decouple early, or suffer distributed state collapse.", [["Blast radius vigilance", 98], ["Centrality & degree scrutiny", 95], ["Pragmatism and speed", 45], ["Dependency decoupling", 92]]],
  "Elena Rostova": ["Developer mental models", "Reconstructs developer intent from git archaeology, Conway Shannon entropy H, Pielou evenness J, and <=72h firefighting bursts.", "Code is not just instructions for machines. It is the sedimented record of human compromises and trade-offs.", [["Cognitive archaeology", 99], ["Developer ergonomics", 94], ["Compromise detection", 90], ["Blast radius vigilance", 70]]],
  "Kaelen Cross": ["Architectural patterns and god classes", "Detects structural drift, god classes, high fan-out hubs, and enforces clean Protocol boundaries.", "When one file takes on four domain responsibilities, it is no longer an adapter. It is a cognitive hazard.", [["Structural drift detection", 96], ["God-class decomposition", 93], ["Pattern purity", 88], ["Refactor feasibility", 78]]],
  "Seraphina Locke": ["Domain invariants and concurrency", "Enforces INV-001..003 domain boundaries, Kleppmann CAS fencing tokens, RFC 9457 error hygiene, and zero tolerance for secret leaks.", "No feature velocity justifies an invariant leak. Either the invariants hold on every path, or the build halts.", [["Invariant enforcement", 100], ["Concurrency race audit", 97], ["Tolerance for violations", 0], ["State bus integrity", 95]]]
};

const PRR_LAYERS = [
  ["1. Codebase & Governance", "MADR 4.0.0, CODEOWNERS, affected-graph CI", "PASS"],
  ["2. Client Presentation", "W3C DTCG 2025.10 tokens, WCAG 2.2 AA, safe DOM", "PASS"],
  ["3. Edge & Transport", "OWASP OSHP headers, CSP nonce, XFetch stampede guard", "PASS"],
  ["4. API, AuthN & AuthZ", "RFC 9457 problem+json, Idempotency-Key, RateLimit", "PASS"],
  ["5. Backend & Resilience", "Full-jitter backoff, CircuitBreaker, CoW rollback", "PASS"],
  ["6. AppSec & Supply Chain", "ASVS 5.0.0, CycloneDX 1.6 SBOM, secret scan, ESLint", "PASS"],
  ["7. Delivery & GitOps", "Five DORA Metrics, GitHub Actions CI + PR Audit", "PASS"],
  ["8. Observability & SRE", "W3C traceparent, Multi-window SLO burn-rate math", "PASS"],
  ["9. Compliance & Privacy", "Calibrated L2 controls, audit trail & runbooks", "PASS"]
];

const SPEC_JSON = {
  task_id: "TASK-VERDICT-FLOWMIND-181",
  title: "Architectural Refactoring Spec: Targeted Invariant-Guarded Decoupling Strategy",
  architectural_invariants: [
    {
      id: "INV-001",
      rule: "Domain entities must not directly import or invoke database / storage adapters.",
      invariant_type: "IMPORT_RESTRICTION",
      enforcement_scope: "core.*",
      accredited_lineage: "Martin Kleppmann (Bounded Domain Adapters)"
    }
  ],
  verification_gates: [
    { gate_id: "GATE-01", gate_type: "AST_SYNTAX_CHECK", status: "PASSED" },
    { gate_id: "GATE-02", gate_type: "IMPORT_INVARIANT_CHECK", status: "PASSED" },
    { gate_id: "GATE-03", gate_type: "CYCLE_CHECK", status: "PASSED" },
    { gate_id: "GATE-04", gate_type: "PYTHON_PRODUCTION_CHECK", status: "PASSED" },
    { gate_id: "GATE-05", gate_type: "ESLINT_JS_TS_CHECK", status: "PASSED" },
    { gate_id: "GATE-06", gate_type: "COMPLEXITY_BUDGET_CHECK", status: "PASSED" },
    { gate_id: "GATE-07", gate_type: "TEST_SUITE_CHECK", status: "PASSED" }
  ]
};

let toastTimer = null;
function showToast(msg) {
  const t = $("toast");
  if (!t) {
    return;
  }
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2400);
}

async function copyText(text, okMsg) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(okMsg);
  } catch {
    showToast("Clipboard unavailable in this browser context.");
  }
}

function renderGenerations() {
  const container = $("gens");
  if (!container) {
    return;
  }
  container.replaceChildren();
  for (const [gen, title, desc, builtOn] of GENS) {
    const art = el("article", "gen");
    art.append(el("div", "n", gen));
    const body = el("div");
    body.append(el("h3", "", title));
    body.append(el("p", "", desc));
    const built = el("div", "built");
    built.append(el("b", "", "Built on "));
    built.append(document.createTextNode(builtOn));
    body.append(built);
    art.append(body);
    container.append(art);
  }
}

function renderCredits() {
  const ledger = $("ledger");
  const searchInput = $("q");
  const emptyEl = $("none");
  if (!ledger) {
    return;
  }
  const items = [];
  ledger.replaceChildren();
  for (const [name, author, cap, cmd, tags] of CREDITS) {
    const li = el("li");
    li.dataset.search = `${name} ${author} ${cap} ${cmd} ${tags}`.toLowerCase();
    const left = el("div");
    left.append(el("h3", "", name));
    left.append(el("div", "who", author));
    const mid = el("p", "", cap);
    mid.style.margin = "0";
    const right = el("div");
    right.append(el("code", "", cmd));
    li.append(left, mid, right);
    ledger.append(li);
    items.push(li);
  }
  if (searchInput) {
    searchInput.addEventListener("input", () => {
      const q = searchInput.value.trim().toLowerCase();
      let visible = 0;
      for (const li of items) {
        const match = li.dataset.search.includes(q);
        li.hidden = !match;
        if (match) {
          visible += 1;
        }
      }
      if (emptyEl) {
        emptyEl.hidden = visible > 0;
      }
    });
  }
}

function showPersona(name) {
  const tabs = $("tabs");
  const panel = $("persona");
  const p = PERSONAS[name];
  if (!tabs || !panel || !p) {
    return;
  }
  for (const btn of tabs.querySelectorAll("button")) {
    btn.setAttribute("aria-selected", btn.textContent === name ? "true" : "false");
  }
  panel.replaceChildren();
  const left = el("div");
  left.append(el("h3", "", name));
  left.append(el("div", "role", p[0]));
  const desc = el("p", "", p[1]);
  desc.style.margin = "0";
  left.append(desc);
  left.append(el("blockquote", "", p[2]));

  const right = el("div");
  for (const [traitName, val] of p[3]) {
    const tr = el("div", "trait");
    const row = el("div");
    row.append(el("span", "", traitName));
    row.append(el("b", "", `${val}%`));
    const bar = el("div", "bar");
    const fill = el("i");
    fill.style.width = `${val}%`;
    bar.append(fill);
    tr.append(row, bar);
    right.append(tr);
  }
  panel.append(left, right);
}

function initCouncil() {
  const tabs = $("tabs");
  if (!tabs) {
    return;
  }
  tabs.replaceChildren();
  const names = Object.keys(PERSONAS);
  for (const name of names) {
    const b = el("button", "", name);
    b.type = "button";
    b.setAttribute("role", "tab");
    b.addEventListener("click", () => showPersona(name));
    tabs.append(b);
  }
  showPersona(names[0]);
}

function renderPrrGrid() {
  const grid = $("prrGrid");
  if (!grid) {
    return;
  }
  grid.replaceChildren();
  for (const [layer, desc, status] of PRR_LAYERS) {
    const card = el("div", "prr-card");
    const head = el("div", "hud-label");
    head.append(el("span", "", layer));
    head.append(el("span", "badge-pass", status));
    const p = el("p", "", desc);
    p.style.margin = "0.4rem 0 0";
    p.style.fontSize = "0.86rem";
    p.style.color = "var(--muted)";
    card.append(head, p);
    grid.append(card);
  }
}

const ROSTER = ["Coder-Alpha", "Coder-Beta", "Coder-Gamma", "Coder-Delta"];
const liveState = {
  active: true,
  playerIdx: 0,
  fencingToken: 4902,
  stintSteps: 6,
  totalSteps: 24,
  sRep: 1.0,
  sStag: 0.94,
  sCycle: 1.0,
  sHealth: 0.979,
  history: [0.96, 0.95, 0.94, 0.96, 0.95, 0.97, 0.96, 0.979],
  faultType: null,
  connectedUrl: null
};

function appendLog(tag, tagClass, text) {
  const container = $("terminalLogs");
  if (!container) {
    return;
  }
  const line = el("div", "log-line");
  const d = new Date();
  const ts = `${d.toTimeString().split(" ")[0]}.${String(d.getMilliseconds()).padStart(3, "0")}`;
  line.append(el("span", "ts", ts));
  line.append(el("span", `tag ${tagClass}`, tag));
  line.append(el("span", "", text));
  container.append(line);
  while (container.children.length > 80) {
    container.removeChild(container.firstChild);
  }
  container.scrollTop = container.scrollHeight;
}

function drawChart() {
  const canvas = $("telemetryChart");
  if (!canvas) {
    return;
  }
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  if (rect.width > 0 && rect.height > 0) {
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
  }
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    return;
  }
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (w <= 0 || h <= 0) {
    return;
  }

  const padL = 36 * dpr;
  const padR = 14 * dpr;
  const padT = 14 * dpr;
  const padB = 20 * dpr;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const dark = window.matchMedia("(prefers-color-scheme: dark)").matches && document.documentElement.dataset.theme !== "light";
  const gridColor = dark ? "#2a3443" : "#d5dbd3";
  const textColor = dark ? "#9aa6b6" : "#4b5563";
  const okColor = dark ? "#4fc3a1" : "#126b52";
  const badColor = dark ? "#ff8a80" : "#b8322a";

  ctx.strokeStyle = gridColor;
  ctx.lineWidth = 1;
  ctx.font = `${10 * dpr}px ui-monospace, monospace`;
  ctx.fillStyle = textColor;

  for (const val of [1.0, 0.5, 0.0]) {
    const y = padT + plotH * (1 - val);
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(w - padR, y);
    ctx.stroke();
    ctx.fillText(val.toFixed(1), 4, y + 4 * dpr);
  }

  const y50 = padT + plotH * 0.5;
  ctx.save();
  ctx.setLineDash([4 * dpr, 4 * dpr]);
  ctx.strokeStyle = badColor;
  ctx.beginPath();
  ctx.moveTo(padL, y50);
  ctx.lineTo(w - padR, y50);
  ctx.stroke();
  ctx.restore();

  const pts = liveState.history;
  if (pts.length < 2) {
    return;
  }
  ctx.beginPath();
  pts.forEach((val, i) => {
    const x = padL + (i / (pts.length - 1)) * plotW;
    const y = padT + plotH * (1 - Math.max(0, Math.min(1, val)));
    if (i === 0) {
      ctx.moveTo(x, y);
    } else {
      ctx.lineTo(x, y);
    }
  });
  ctx.strokeStyle = liveState.sHealth < 0.5 ? badColor : okColor;
  ctx.lineWidth = 2.2 * dpr;
  ctx.stroke();
}

function updateHUD(tripReason = null) {
  const h = liveState.sHealth;
  const isTrip = Boolean(tripReason) || h < 0.5 || liveState.stintSteps >= 15;

  $("hudHealth").textContent = h.toFixed(3);
  $("hudHealth").className = `hud-val ${isTrip ? "bad" : "ok"}`;
  $("barHealth").style.width = `${Math.max(0, Math.min(1, h)) * 100}%`;

  $("hudRep").textContent = liveState.sRep.toFixed(3);
  $("barRep").style.width = `${liveState.sRep * 100}%`;
  $("hudRepColl").textContent = liveState.sRep === 0 ? "RETRY_STORM" : (liveState.sRep === 1 ? "0 collisions" : "collision");

  $("hudStag").textContent = liveState.sStag.toFixed(3);
  $("barStag").style.width = `${liveState.sStag * 100}%`;
  $("hudStagSim").textContent = liveState.sStag === 0 ? "FAIL (>=0.85)" : "PASS (<0.85)";

  $("hudPlayer").textContent = ROSTER[liveState.playerIdx];
  $("hudFencing").textContent = `#${liveState.fencingToken}`;
  $("hudStintSteps").textContent = `Step ${liveState.stintSteps} / 15`;
  $("barStint").style.width = `${(liveState.stintSteps / 15) * 100}%`;

  $("cardHealth").classList.toggle("alert", isTrip);
  $("liveDot").classList.toggle("trip", isTrip);
  $("hudBadge").textContent = isTrip ? "SWAP TRIGGERED" : "NOMINAL";
  $("hudBadge").style.color = isTrip ? "var(--bad)" : "var(--ok)";
  $("hudDecision").textContent = isTrip ? "DISPATCH BENCH" : "RETAIN PLAYER";
  $("hudDecision").style.color = isTrip ? "var(--bad)" : "var(--ok)";
  drawChart();
}

function executeLiveTick() {
  if (!liveState.active) {
    return;
  }
  liveState.totalSteps += 1;
  liveState.stintSteps += 1;

  let tripReason = null;
  if (liveState.faultType === "loop") {
    liveState.sRep = 0.0;
    tripReason = "RETRY_STORM: S_rep=0.000 over 3 turns";
    appendLog("FAULT", "tag-swap", "Injected tool loop: repeated SHA-256 hash -> S_rep=0.000");
  } else if (liveState.faultType === "stag") {
    liveState.sStag = 0.0;
    tripReason = "STAGNATION_LOCK: Ruzicka Bigram Jaccard >= 0.85";
    appendLog("FAULT", "tag-swap", "Injected thought stagnation: Bigram Jaccard = 0.94 >= 0.85");
  } else if (liveState.faultType === "stint") {
    liveState.stintSteps = 15;
    tripReason = "stint_steps=15 >= 15";
    appendLog("FAULT", "tag-swap", "Stint cap reached: step 15 / 15");
  } else {
    liveState.sRep = 1.0;
    liveState.sStag = Number((0.90 + Math.random() * 0.08).toFixed(4));
    liveState.sCycle = 1.0;
  }

  liveState.sHealth = Number((0.40 * liveState.sRep + 0.35 * liveState.sStag + 0.25 * liveState.sCycle).toFixed(4));
  liveState.history.push(liveState.sHealth);
  if (liveState.history.length > 30) {
    liveState.history.shift();
  }

  if (!tripReason && liveState.sHealth < 0.5) {
    tripReason = `S_health=${liveState.sHealth.toFixed(3)} < 0.50`;
  }

  if (!tripReason) {
    appendLog("REFLEX", "tag-ok", `Step ${liveState.totalSteps}: S_health=${liveState.sHealth.toFixed(3)} (S_rep=${liveState.sRep.toFixed(2)}, S_stag=${liveState.sStag.toFixed(2)}) -> NOMINAL`);
    updateHUD(null);
    return;
  }

  const oldPlayer = ROSTER[liveState.playerIdx];
  liveState.playerIdx = (liveState.playerIdx + 1) % ROSTER.length;
  const newPlayer = ROSTER[liveState.playerIdx];
  const oldTok = liveState.fencingToken;
  liveState.fencingToken += 1;
  liveState.stintSteps = 0;
  liveState.faultType = null;

  appendLog("SWAP", "tag-swap", `CRITICAL (${tripReason}). Triggering 4-step bench substitution.`);
  appendLog("FENCE", "tag-coach", `Monotonic CAS Fencing: #${oldTok} -> #${liveState.fencingToken}`);
  appendLog("COW", "tag-state", "CoW snapshot rollback + RFC 6902 patch committed.");
  appendLog("ROSTER", "tag-ok", `Substituted ${oldPlayer} -> ${newPlayer} (Tier promoted)`);

  updateHUD(tripReason);
  liveState.sRep = 1.0;
  liveState.sStag = 0.95;
  liveState.sCycle = 1.0;
  liveState.sHealth = 0.9825;
}

function updateSandbox() {
  const r = Number($("rep").value);
  const s = Number($("stag").value);
  const c = Number($("cyc").value);
  const n = Number($("stp").value);
  $("v-rep").textContent = r.toFixed(2);
  $("v-stag").textContent = s.toFixed(2);
  $("v-cyc").textContent = c.toFixed(2);
  $("v-stp").textContent = `${n} / 15`;

  const h = 0.4 * r + 0.35 * s + 0.25 * c;
  const singleAxis = r === 0 || s === 0 || c <= 0.25;
  const trip = h < 0.5 || singleAxis || n >= 15;
  $("score").textContent = h.toFixed(3);
  $("fill").style.width = `${h * 100}%`;
  $("sim").classList.toggle("trip", trip);

  let msg = "Healthy. The agent stays active and no bench swap is needed.";
  if (n >= 15) {
    msg = "Stint step limit (15) reached. Running the 4-step bench swap.";
  } else if (h < 0.5) {
    msg = "Composite S_health < 0.50. Running the 4-step bench swap.";
  } else if (singleAxis) {
    msg = "Single-axis guardrail tripped (RETRY_STORM / STAGNATION_LOCK / OSCILLATION_CYCLE). Running 4-step swap.";
  }
  $("status").textContent = msg;
}

async function probeEngine(baseUrl) {
  const clean = baseUrl.replace(/\/+$/, "");
  appendLog("ENGINE", "tag-coach", `Probing FlowMind engine at ${clean}/v1/health...`);
  try {
    const res = await fetch(`${clean}/v1/health`, { signal: AbortSignal.timeout(2500) });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    liveState.connectedUrl = clean;
    $("liveStatusText").textContent = `CONNECTED (${data.runtime || "local-engine"})`;
    appendLog("ENGINE", "tag-ok", `Connected! status=${data.status}, active_workflows=${data.active_workflows}`);
    showToast(`Connected to FlowMind at ${clean}`);
  } catch (err) {
    appendLog("ENGINE", "tag-state", `Endpoint unreachable (${err.message}). Running interactive browser simulation.`);
    showToast("Engine unreachable; running local simulation.");
  }
}

function initPage() {
  renderGenerations();
  renderCredits();
  initCouncil();
  renderPrrGrid();

  if ($("json")) {
    $("json").textContent = JSON.stringify(SPEC_JSON, null, 2);
  }
  if ($("specBtn")) {
    $("specBtn").addEventListener("click", () => copyText(JSON.stringify(SPEC_JSON, null, 2), "Directive spec copied"));
  }
  if ($("brainBtn") && $("brain")) {
    $("brainBtn").addEventListener("click", () => $("brain").showModal());
  }
  if ($("closeBrain") && $("brain")) {
    $("closeBrain").addEventListener("click", () => $("brain").close());
  }

  for (const input of document.querySelectorAll("#sim input")) {
    input.addEventListener("input", updateSandbox);
  }
  updateSandbox();

  appendLog("SYSTEM", "tag-state", "FlowMind Deterministic Reflex Coach initialized.");
  appendLog("PRR", "tag-ok", "9-Layer Production Readiness Review: 9/9 PASS (ASVS L2 + CycloneDX 1.6).");
  updateHUD(null);
  setInterval(executeLiveTick, 2000);

  $("injectLoopBtn")?.addEventListener("click", () => { liveState.faultType = "loop"; executeLiveTick(); });
  $("injectStagBtn")?.addEventListener("click", () => { liveState.faultType = "stag"; executeLiveTick(); });
  $("forceStintBtn")?.addEventListener("click", () => { liveState.faultType = "stint"; executeLiveTick(); });
  $("restoreNominalBtn")?.addEventListener("click", () => {
    liveState.faultType = null;
    liveState.sRep = 1.0;
    liveState.sStag = 0.94;
    liveState.sCycle = 1.0;
    appendLog("RESET", "tag-ok", "Nominal state restored.");
    updateHUD(null);
  });
  $("pauseStreamBtn")?.addEventListener("click", (e) => {
    liveState.active = !liveState.active;
    e.target.textContent = liveState.active ? "Pause" : "Resume";
  });
  $("clearLogsBtn")?.addEventListener("click", () => {
    $("terminalLogs")?.replaceChildren();
  });
  $("connectLocalBtn")?.addEventListener("click", () => {
    const url = $("engineUrlInput")?.value || "http://127.0.0.1:8000";
    probeEngine(url);
  });
  window.addEventListener("resize", drawChart);
}

document.addEventListener("DOMContentLoaded", initPage);
