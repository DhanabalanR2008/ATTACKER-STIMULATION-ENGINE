/* ─────────────────────────────────────────────────────────────
   Attacker Simulation Engine · Frontend JS
   Fixed: No blinking — health check only updates DOM on change
   ───────────────────────────────────────────────────────────── */

const API = "http://127.0.0.1:8000/api";

// ── State ────────────────────────────────────────────────────
let currentAttack  = "phishing";
let currentSession = null;
let eventSource    = null;
let sessions       = [];
let lastStatus     = null;   // ← tracks last known backend status

// Chart instances
let mainChart = null;
let cpuChart  = null;
let memChart  = null;
let currentChartType = "line";

// Chart data buffers
const chartData = { labels: [], primary: [], secondary: [] };
const cpuData   = { labels: [], values: [] };
const memData   = { labels: [], values: [] };
const MAX_POINTS = 40;

// ── Backend Health ───────────────────────────────────────────
// Only updates the DOM when status actually CHANGES
// Runs every 30s instead of 5s — stops the blinking
async function checkBackend() {
  try {
    const r = await fetch(`${API}/health/`, { signal: AbortSignal.timeout(3000) });
    if (r.ok) {
      if (lastStatus !== "online") {
        document.getElementById("backendDot").className     = "status-dot online";
        document.getElementById("backendStatus").textContent = "Django Backend Online";
        lastStatus = "online";
      }
      return true;
    }
  } catch {/* ignore fetch errors */}

  if (lastStatus !== "offline") {
    document.getElementById("backendDot").className     = "status-dot offline";
    document.getElementById("backendStatus").textContent = "Backend Offline — run: python manage.py runserver";
    lastStatus = "offline";
  }
  return false;
}

// Check once immediately on load, then every 30 seconds
checkBackend();
setInterval(checkBackend, 30000);

// ── Attack Selection ─────────────────────────────────────────
function selectAttack(el) {
  document.querySelectorAll(".attack-card").forEach(c => c.classList.remove("active"));
  el.classList.add("active");
  currentAttack = el.dataset.type;
}

function setTarget(val) {
  document.getElementById("targetInput").value = val;
}

// ── Simulation Controls ──────────────────────────────────────
async function startSimulation() {
  if (!(await checkBackend())) {
    addLog("ERROR", "Django backend is offline. Run: python manage.py runserver", "warning");
    return;
  }

  const target    = document.getElementById("targetInput").value.trim() || "demo-target.local";
  const intensity = document.getElementById("intensitySlider").value;
  const duration  = document.getElementById("durationSlider").value;

  // Reset UI
  clearLogs();
  document.getElementById("alertList").innerHTML = '<p class="no-alerts">No alerts yet</p>';
  document.getElementById("resultCard").style.display = "none";
  document.getElementById("progressWrap").style.display = "flex";
  document.getElementById("startBtn").disabled = true;
  document.getElementById("stopBtn").disabled  = false;
  resetChartData();
  initCharts();

  try {
    const resp = await fetch(`${API}/simulate/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ attack_type: currentAttack, target, intensity, duration })
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "Failed to start");

    currentSession = data.session_id;
    addLog("SYSTEM", `Session ${currentSession} started — ${currentAttack.toUpperCase()} attack on ${target}`, "status");
    streamLogs(currentSession);
    sessions.unshift({ id: currentSession, attack_type: currentAttack, target, status: "running", started_at: new Date().toISOString() });
    renderSessionHistory();

  } catch (err) {
    addLog("ERROR", `Failed to start simulation: ${err.message}`, "warning");
    resetButtons();
  }
}

async function stopSimulation() {
  if (!currentSession) return;
  await fetch(`${API}/simulate/${currentSession}/stop/`, { method: "POST" });
  if (eventSource) eventSource.close();
  addLog("SYSTEM", "Simulation stopped by user.", "status");
  resetButtons();
  updateSessionStatus(currentSession, "stopped");
}

// ── SSE Streaming ────────────────────────────────────────────
function streamLogs(sessionId) {
  if (eventSource) eventSource.close();
  eventSource = new EventSource(`${API}/simulate/${sessionId}/stream/`);

  eventSource.onmessage = (e) => {
    const msg = JSON.parse(e.data);

    switch (msg.type) {
      case "connected":
        addLog("SSE", `Connected to Django stream`, "status");
        break;

      case "status":
        addLog("STATUS", msg.message, "status");
        break;

      case "log":
        addLog(msg.stage, msg.message, msg.level || "info");
        break;

      case "alert":
        addAlert(msg.message);
        break;

      case "metrics":
        updateMetrics(msg.data);
        pushChartPoint(msg.data);
        updateProgress(msg.data.progress || 0);
        break;

      case "complete":
        addLog("DONE", "Simulation complete ✓", "status");
        showResult(msg.result);
        resetButtons();
        updateSessionStatus(sessionId, "completed");
        eventSource.close();
        break;

      case "done":
        eventSource.close();
        break;
    }
  };

  eventSource.onerror = () => {
    // Closes naturally when simulation ends — safe to ignore
  };
}

// ── Log Terminal ─────────────────────────────────────────────
function addLog(stage, message, level = "info") {
  const terminal = document.getElementById("terminal");
  const placeholder = terminal.querySelector(".terminal-placeholder");
  if (placeholder) placeholder.remove();

  const time = new Date().toTimeString().slice(0, 8);
  const line = document.createElement("div");
  line.className = "log-line";
  line.innerHTML = `
    <span class="log-time">[${time}]</span>
    <span class="log-stage ${level}">${stage}</span>
    <span class="log-msg">${escHtml(message)}</span>
  `;
  terminal.appendChild(line);
  terminal.scrollTop = terminal.scrollHeight;
}

function clearLogs() {
  document.getElementById("terminal").innerHTML = "";
}

// ── Alerts ───────────────────────────────────────────────────
function addAlert(message) {
  const list = document.getElementById("alertList");
  const noAlerts = list.querySelector(".no-alerts");
  if (noAlerts) noAlerts.remove();

  const item = document.createElement("div");
  item.className = "alert-item";
  item.innerHTML = `<div>${escHtml(message)}</div><div class="at">${new Date().toLocaleTimeString()}</div>`;
  list.prepend(item);
}

// ── Metric Pills ─────────────────────────────────────────────
function updateMetrics(data) {
  const pillA = document.getElementById("pillA");
  const pillB = document.getElementById("pillB");
  const pillC = document.getElementById("pillC");
  const pillD = document.getElementById("pillD");

  pillC.querySelector(".pill-label").textContent = `${Math.round(data.cpu || 0)}%`;
  pillC.querySelector(".pill-key").textContent   = "CPU Usage";
  pillD.querySelector(".pill-label").textContent = `${Math.round(data.memory || 0)}%`;
  pillD.querySelector(".pill-key").textContent   = "Memory";

  if (currentAttack === "phishing") {
    pillA.querySelector(".pill-label").textContent = fmtNum(data.emails_sent || 0);
    pillA.querySelector(".pill-key").textContent   = "Emails Sent";
    pillB.querySelector(".pill-label").textContent = data.credentials_captured || 0;
    pillB.querySelector(".pill-key").textContent   = "Creds Captured";
  } else if (currentAttack === "brute_force") {
    pillA.querySelector(".pill-label").textContent = fmtNum(data.attempts || 0);
    pillA.querySelector(".pill-key").textContent   = "Attempts";
    pillB.querySelector(".pill-label").textContent = data.successes || 0;
    pillB.querySelector(".pill-key").textContent   = "Successes";
  } else if (currentAttack === "ddos") {
    pillA.querySelector(".pill-label").textContent = fmtNum(data.packets_sent || 0);
    pillA.querySelector(".pill-key").textContent   = "Packets Sent";
    pillB.querySelector(".pill-label").textContent = `${data.bandwidth_gbps || 0} Gbps`;
    pillB.querySelector(".pill-key").textContent   = "Bandwidth";
  }
}

// ── Progress Bar ─────────────────────────────────────────────
function updateProgress(pct) {
  document.getElementById("progressFill").style.width  = `${pct}%`;
  document.getElementById("progressLabel").textContent = `${pct}%`;
}

// ── Charts ───────────────────────────────────────────────────
function resetChartData() {
  chartData.labels   = [];
  chartData.primary  = [];
  chartData.secondary = [];
  cpuData.labels  = [];
  cpuData.values  = [];
  memData.labels  = [];
  memData.values  = [];
}

function initCharts() {
  if (mainChart) mainChart.destroy();
  if (cpuChart)  cpuChart.destroy();
  if (memChart)  memChart.destroy();

  const labels = {
    phishing:    ["Emails Sent", "Creds Captured"],
    brute_force: ["Attempts", "Successes"],
    ddos:        ["Packets (K)", "Bandwidth (Mbps)"]
  };
  const [la, lb] = labels[currentAttack] || ["Primary", "Secondary"];

  const mainCtx = document.getElementById("mainChart").getContext("2d");
  mainChart = new Chart(mainCtx, {
    type: currentChartType === "doughnut" ? "doughnut" : "line",
    data: {
      labels: chartData.labels,
      datasets: [
        {
          label: la,
          data: chartData.primary,
          borderColor: "#58a6ff",
          backgroundColor: currentChartType === "bar" ? "rgba(88,166,255,.4)" : "rgba(88,166,255,.1)",
          fill: true, tension: 0.4, pointRadius: 0
        },
        {
          label: lb,
          data: chartData.secondary,
          borderColor: "#3fb950",
          backgroundColor: currentChartType === "bar" ? "rgba(63,185,80,.4)" : "rgba(63,185,80,.1)",
          fill: true, tension: 0.4, pointRadius: 0
        }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { labels: { color: "#7d8590", font: { size: 11 } } } },
      scales: currentChartType !== "doughnut" ? {
        x: { ticks: { color: "#7d8590", maxTicksLimit: 8 }, grid: { color: "#21262d" } },
        y: { ticks: { color: "#7d8590" }, grid: { color: "#21262d" } }
      } : {}
    }
  });

  const cpuCtx = document.getElementById("cpuChart").getContext("2d");
  cpuChart = new Chart(cpuCtx, miniChartConfig(cpuData, "#f0883e"));

  const memCtx = document.getElementById("memChart").getContext("2d");
  memChart = new Chart(memCtx, miniChartConfig(memData, "#bc8cff"));
}

function miniChartConfig(data, color) {
  return {
    type: "line",
    data: {
      labels: data.labels,
      datasets: [{ data: data.values, borderColor: color, backgroundColor: color + "22", fill: true, tension: 0.4, pointRadius: 0 }]
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false } },
      scales: { x: { display: false }, y: { display: false, min: 0, max: 100 } }
    }
  };
}

let tickCounter = 0;
function pushChartPoint(data) {
  tickCounter++;
  if (tickCounter % 2 !== 0) return; // throttle to every other update

  const label = new Date().toLocaleTimeString("en", { hour12: false });

  let primary = 0, secondary = 0;
  if (currentAttack === "phishing")    { primary = data.emails_sent || 0;          secondary = data.credentials_captured || 0; }
  if (currentAttack === "brute_force") { primary = data.attempts || 0;             secondary = data.successes || 0; }
  if (currentAttack === "ddos")        { primary = (data.packets_sent || 0) / 1000; secondary = (data.bandwidth_gbps || 0) * 100; }

  push(chartData.labels,    label);
  push(chartData.primary,   primary);
  push(chartData.secondary, secondary);
  push(cpuData.labels,  label);
  push(cpuData.values,  data.cpu || 0);
  push(memData.labels,  label);
  push(memData.values,  data.memory || 0);

  if (mainChart) {
    mainChart.data.labels           = chartData.labels;
    mainChart.data.datasets[0].data = chartData.primary;
    mainChart.data.datasets[1].data = chartData.secondary;
    mainChart.update("none");
  }
  if (cpuChart) {
    cpuChart.data.labels           = cpuData.labels;
    cpuChart.data.datasets[0].data = cpuData.values;
    cpuChart.update("none");
  }
  if (memChart) {
    memChart.data.labels           = memData.labels;
    memChart.data.datasets[0].data = memData.values;
    memChart.update("none");
  }
}

function push(arr, val) {
  arr.push(val);
  if (arr.length > MAX_POINTS) arr.shift();
}

function switchChart(type, btn) {
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  btn.classList.add("active");
  currentChartType = type;
  initCharts();
}

// ── Result Report ─────────────────────────────────────────────
function showResult(result) {
  const card   = document.getElementById("resultCard");
  const risk   = result.risk_score || 0;
  const rClass = risk < 30 ? "risk-low" : risk < 70 ? "risk-medium" : "risk-high";
  const rLabel = risk < 30 ? "Low Risk"  : risk < 70 ? "Medium Risk"  : "High Risk";

  let statsHtml = "";
  if (result.attack_type === "Phishing") {
    statsHtml = statGrid([
      ["Emails Sent",          fmtNum(result.metrics?.emails_sent || 0)],
      ["Creds Captured",       result.metrics?.credentials_captured || 0],
      ["Accounts Compromised", result.metrics?.accounts_compromised || 0],
      ["Risk Score",           risk + "/100"]
    ]);
  } else if (result.attack_type === "Brute Force") {
    statsHtml = statGrid([
      ["Total Attempts",   fmtNum(result.metrics?.total_attempts || 0)],
      ["Successful Logins", result.metrics?.successful_logins || 0],
      ["Accounts Locked",  result.metrics?.accounts_locked || 0],
      ["Risk Score",       risk + "/100"]
    ]);
  } else {
    statsHtml = statGrid([
      ["Total Packets",    fmtNum(result.metrics?.total_packets || 0)],
      ["Peak BW (Gbps)",   result.metrics?.peak_bandwidth_gbps || 0],
      ["Downtime (s)",     result.metrics?.downtime_seconds || 0],
      ["Risk Score",       risk + "/100"]
    ]);
  }

  document.getElementById("resultContent").innerHTML = `
    <span class="risk-badge ${rClass}">${rLabel} · ${risk}/100</span>
    ${statsHtml}
    <p style="font-size:12px;font-weight:700;color:var(--orange);margin-bottom:6px;margin-top:12px;">⚠ Vulnerabilities Found</p>
    <ul class="vuln-list">${(result.vulnerabilities || []).map(v => `<li>${escHtml(v)}</li>`).join("")}</ul>
    <p style="font-size:12px;font-weight:700;color:var(--green);margin-bottom:6px;margin-top:12px;">✔ Recommendations</p>
    <ul class="rec-list">${(result.recommendations || []).map(r => `<li>${escHtml(r)}</li>`).join("")}</ul>
  `;
  card.style.display = "block";

  // Switch to doughnut risk score chart on completion
  if (mainChart) {
    mainChart.destroy();
    const ctx = document.getElementById("mainChart").getContext("2d");
    mainChart = new Chart(ctx, {
      type: "doughnut",
      data: {
        labels: ["Risk Score", "Safe Zone"],
        datasets: [{
          data: [risk, 100 - risk],
          backgroundColor: [risk < 30 ? "#3fb950" : risk < 70 ? "#d29922" : "#f85149", "#21262d"],
          borderWidth: 0
        }]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: "#7d8590" } },
          tooltip: { callbacks: { label: (i) => ` ${i.label}: ${i.parsed}` } }
        },
        cutout: "65%"
      }
    });
  }
}

function statGrid(items) {
  return `<div class="result-grid">${items.map(([k, v]) => `
    <div class="r-stat">
      <div class="r-stat-val">${v}</div>
      <div class="r-stat-key">${k}</div>
    </div>`).join("")}</div>`;
}

// ── Session History ───────────────────────────────────────────
function renderSessionHistory() {
  const icons = { phishing: "🎣", brute_force: "💥", ddos: "🌊" };
  const container = document.getElementById("sessionHistory");
  if (sessions.length === 0) {
    container.innerHTML = '<p class="no-alerts">No sessions yet</p>';
    return;
  }
  container.innerHTML = sessions.slice(0, 10).map(s => `
    <div class="session-item">
      <span class="s-icon">${icons[s.attack_type] || "⚔️"}</span>
      <div class="s-info">
        <div class="s-type">${s.attack_type.replace("_", " ").toUpperCase()}</div>
        <div class="s-meta">${s.target} · ${s.id}</div>
      </div>
      <span class="s-badge ${s.status}">${s.status}</span>
    </div>
  `).join("");
}

function updateSessionStatus(id, status) {
  const s = sessions.find(x => x.id === id);
  if (s) s.status = status;
  renderSessionHistory();
}

// ── Helpers ───────────────────────────────────────────────────
function resetButtons() {
  document.getElementById("startBtn").disabled = false;
  document.getElementById("stopBtn").disabled  = true;
}

function fmtNum(n) {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 1_000)     return (n / 1_000).toFixed(1) + "K";
  return String(n);
}

function escHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ── Init ─────────────────────────────────────────────────────
initCharts();
