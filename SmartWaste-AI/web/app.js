/* SmartWaste AI — Frontend Web SPA (Public Welcome + Try + Console Admin) */
const CLASS_COLORS = {
  plastic: "#2563eb",
  glass: "#059669",
  metal: "#4b5563",
  paper: "#d97706",
  other: "#7c3aed",
};
const CLASS_LABELS = {
  plastic: "Plastique",
  glass: "Verre",
  metal: "Métal",
  paper: "Papier",
  other: "Autre",
};

const state = {
  lang: localStorage.getItem("sw_lang") || "fr",
  theme: localStorage.getItem("sw_theme") || "light",
  token: sessionStorage.getItem("sw_token") || "",
  user: JSON.parse(sessionStorage.getItem("sw_user") || "null"),
  activeTab: "overview",
  histSkip: 0,
  histLimit: 15,
  selectedEvent: null,
  charts: {},
  pubBlob: null,
  admBlob: null,
};

function t(key) {
  return (window.SW_I18N && window.SW_I18N[state.lang] && window.SW_I18N[state.lang][key]) || key;
}

function setTheme(theme) {
  state.theme = theme === "dark" ? "dark" : "light";
  localStorage.setItem("sw_theme", state.theme);
  document.documentElement.setAttribute("data-theme", state.theme);
  const moon = document.getElementById("icon-moon");
  const sun = document.getElementById("icon-sun");
  if (moon && sun) {
    moon.classList.toggle("hidden", state.theme === "dark");
    sun.classList.toggle("hidden", state.theme !== "dark");
  }
}
window.toggleTheme = () => setTheme(state.theme === "dark" ? "light" : "dark");

function setLanguage(lang) {
  if (!window.SW_I18N || !window.SW_I18N[lang]) return;
  state.lang = lang;
  localStorage.setItem("sw_lang", lang);
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  const dict = window.SW_I18N[lang];
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (dict[key] !== undefined) el.textContent = dict[key];
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (dict[key] !== undefined) el.setAttribute("placeholder", dict[key]);
  });
  document.querySelectorAll(".lang-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.lang === lang);
  });
  Object.assign(CLASS_LABELS, (window.SW_CLASS_LABELS && window.SW_CLASS_LABELS[lang]) || {});
  if (state.initialized) {
    if (state.apiOk !== undefined) {
      $("api-status-text").textContent = state.apiOk ? t("api_online") : t("api_offline");
    }
    if (state.token && state.user) {
      switchAdminTab(state.activeTab);
    }
  }
}
window.setLanguage = setLanguage;

const $ = (id) => document.getElementById(id);

async function apiFetch(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401 && state.token) {
    clearAuth();
  }
  if (!res.ok) {
    let msg = `Erreur HTTP ${res.status}`;
    try {
      const d = await res.json();
      if (d.detail) msg = d.detail;
    } catch (_) {}
    throw new Error(msg);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res;
}

function setAuth(token, user) {
  state.token = token;
  state.user = user;
  sessionStorage.setItem("sw_token", token);
  sessionStorage.setItem("sw_user", JSON.stringify(user));
  updateAuthUI();
  state.initialized = true;
}

function clearAuth() {
  state.token = "";
  state.user = null;
  sessionStorage.removeItem("sw_token");
  sessionStorage.removeItem("sw_user");
  updateAuthUI();
  state.initialized = true;
}

function updateAuthUI() {
  const isAdmin = Boolean(state.token && state.user);
  $("public-view").classList.toggle("hidden", isAdmin);
  $("admin-view").classList.toggle("hidden", !isAdmin);
  $("public-nav").classList.toggle("hidden", isAdmin);
  $("admin-nav").classList.toggle("hidden", !isAdmin);
  $("btn-open-login").classList.toggle("hidden", isAdmin);
  $("admin-user-box").classList.toggle("hidden", !isAdmin);
  if (isAdmin) {
    $("admin-username-label").textContent = state.user.username || "admin";
    switchAdminTab(state.activeTab);
  } else {
    loadPublicStats();
  }
}

// ── Init & Health ──────────────────────────────────────────────────────
async function init() {
  try {
    await apiFetch("/health");
    state.apiOk = true;
    $("api-status-pill").classList.add("ok");
    $("api-status-text").textContent = t("api_online");
  } catch {
    state.apiOk = false;
    $("api-status-pill").classList.add("ko");
    $("api-status-text").textContent = t("api_offline");
  }

  try {
    const mdl = await apiFetch("/model");
    const modeLabel = mdl.mock ? "Mode : Simulation" : `Mode : ${mdl.model_version}`;
    $("hero-model-mode").textContent = mdl.mock ? "Simulation · Actif" : `${mdl.model_version} · Actif`;
    $("public-model-badge").textContent = modeLabel;
  } catch {}

  if (state.token) {
    try {
      const me = await apiFetch("/auth/me");
      state.user = me;
    } catch {
      clearAuth();
    }
  }
  updateAuthUI();
  state.initialized = true;
}

async function loadPublicStats() {
  try {
    const s = await apiFetch("/stats/summary");
    $("hero-stat-events").textContent = s.events ?? 0;
    $("hero-stat-dets").textContent = s.detections ?? 0;
    $("hero-stat-conf").textContent = `${Math.round((s.avg_confidence || 0) * 100)}%`;
    $("about-events").textContent = s.events ?? 0;
    $("about-detections").textContent = s.detections ?? 0;
    $("about-conf").textContent = `${Math.round((s.avg_confidence || 0) * 100)}%`;
  } catch {}
}

// ── Image & BBox Canvas Helpers ────────────────────────────────────────
function makeSampleBlob(seedOffset = 0) {
  return new Promise((resolve) => {
    const c = document.createElement("canvas");
    c.width = 800;
    c.height = 500;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#e2e8f0";
    ctx.fillRect(0, 0, c.width, c.height);
    const colors = Object.values(CLASS_COLORS);
    for (let i = 0; i < 12; i++) {
      ctx.fillStyle = colors[(i + seedOffset) % colors.length];
      const x = ((i * 137 + seedOffset * 41) % 660) + 30;
      const y = ((i * 97 + seedOffset * 29) % 360) + 30;
      ctx.beginPath();
      ctx.roundRect(x, y, 60 + (i % 4) * 20, 45 + (i % 3) * 20, 10);
      ctx.fill();
    }
    c.toBlob((blob) => resolve(blob), "image/png");
  });
}

function drawDetectionsOnCanvas(canvas, blob, detections, isMock) {
  const img = new Image();
  const url = URL.createObjectURL(blob);
  img.onload = () => {
    canvas.width = img.width;
    canvas.height = img.height;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(img, 0, 0);
    const sx = isMock ? img.width / 850 : 1;
    const sy = isMock ? img.height / 650 : 1;
    detections.forEach((d) => {
      const b = d.bbox;
      const x = b.x * sx, y = b.y * sy, w = b.width * sx, h = b.height * sy;
      const col = CLASS_COLORS[d.class] || "#334155";
      ctx.strokeStyle = col;
      ctx.lineWidth = Math.max(3, Math.round(img.width / 250));
      ctx.strokeRect(x, y, w, h);
      const label = `${CLASS_LABELS[d.class] || d.class} ${Math.round(d.confidence * 100)}%`;
      ctx.font = "bold 14px Segoe UI, sans-serif";
      const tw = ctx.measureText(label).width + 12;
      ctx.fillStyle = col;
      ctx.fillRect(x, Math.max(0, y - 22), tw, 22);
      ctx.fillStyle = "#fff";
      ctx.fillText(label, x + 6, Math.max(15, y - 6));
    });
    URL.revokeObjectURL(url);
  };
  img.src = url;
}

function renderDetChips(container, detections) {
  container.innerHTML = detections.length
    ? detections
        .map(
          (d) =>
            `<span class="det-chip"><span class="cdot" style="background:${CLASS_COLORS[d.class] || "#64748b"}"></span>` +
            `${CLASS_LABELS[d.class] || d.class} · ${Math.round(d.confidence * 100)}%</span>`
        )
        .join("")
    : `<span class="muted">Aucun déchet détecté sur cette image.</span>`;
}

// ── Public Try & Analyze ───────────────────────────────────────────────
$("pub-file-input").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (!f) return;
  state.pubBlob = f;
  $("pub-file-label").textContent = f.name;
  $("pub-btn-predict").disabled = false;
});

$("pub-btn-sample").addEventListener("click", async () => {
  state.pubBlob = await makeSampleBlob(Math.floor(Math.random() * 50));
  $("pub-file-label").textContent = "image_essai.png (prête)";
  $("pub-btn-predict").disabled = false;
});

$("pub-btn-predict").addEventListener("click", async () => {
  if (!state.pubBlob) return;
  $("pub-btn-predict").disabled = true;
  $("pub-result-meta").textContent = "Analyse en cours…";
  try {
    const fd = new FormData();
    fd.append("file", state.pubBlob, "image.png");
    const res = await apiFetch("/predict", { method: "POST", body: fd });
    const dets = res.event.detections || [];
    $("pub-placeholder").classList.add("hidden");
    drawDetectionsOnCanvas($("pub-canvas"), state.pubBlob, dets, res.model?.mock);
    $("pub-result-meta").textContent = `${res.event.event_id} · ${res.model?.mock ? "Simulation" : res.model?.model_version}`;
    $("pub-kpi-count").textContent = dets.length;
    const avg = dets.length ? dets.reduce((a, d) => a + d.confidence, 0) / dets.length : 0;
    $("pub-kpi-conf").textContent = dets.length ? `${Math.round(avg * 100)}%` : "—";
    const counts = {};
    dets.forEach((d) => (counts[d.class] = (counts[d.class] || 0) + 1));
    const top = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
    $("pub-kpi-top").textContent = top ? CLASS_LABELS[top[0]] || top[0] : "—";
    renderDetChips($("pub-det-list"), dets);
    loadPublicStats();
  } catch (err) {
    $("pub-result-meta").textContent = err.message;
  } finally {
    $("pub-btn-predict").disabled = false;
  }
});

$("pub-btn-video").addEventListener("click", async () => {
  $("pub-result-meta").textContent = "Analyse de 4 trames vidéo…";
  const mediaId = `VID_PUB_${Date.now().toString().slice(-4)}`;
  const alertsTriggered = [];
  let lastRes = null, lastBlob = null;
  for (let i = 0; i < 4; i++) {
    lastBlob = await makeSampleBlob(i);
    const fd = new FormData();
    fd.append("file", lastBlob, `frame_${i}.png`);
    lastRes = await apiFetch(`/predict?media_id=${mediaId}&media_type=video&frame_index=${i}`, { method: "POST", body: fd });
    (lastRes.storage?.alerts || []).forEach((a) => alertsTriggered.push(a));
  }
  if (lastRes && lastBlob) {
    $("pub-placeholder").classList.add("hidden");
    drawDetectionsOnCanvas($("pub-canvas"), lastBlob, lastRes.event.detections || [], lastRes.model?.mock);
    $("pub-result-meta").textContent = `Séquence ${mediaId} (4 trames) · Alertes : ${[...new Set(alertsTriggered)].join(", ") || "aucune"}`;
    $("pub-kpi-count").textContent = lastRes.event.detection_count;
    renderDetChips($("pub-det-list"), lastRes.event.detections || []);
    loadPublicStats();
  }
});

// ── Login Modal & Auth ─────────────────────────────────────────────────
$("btn-open-login").addEventListener("click", () => {
  $("login-error").classList.add("hidden");
  $("login-modal").classList.remove("hidden");
  $("login-password").focus();
});
$("btn-close-login").addEventListener("click", () => $("login-modal").classList.add("hidden"));
$("login-modal").addEventListener("click", (e) => {
  if (e.target === $("login-modal")) $("login-modal").classList.add("hidden");
});

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("login-error").classList.add("hidden");
  try {
    const data = await apiFetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: $("login-username").value.trim(),
        password: $("login-password").value,
      }),
    });
    $("login-modal").classList.add("hidden");
    $("login-password").value = "";
    setAuth(data.access_token, data.user);
  } catch (err) {
    $("login-error").textContent = err.message;
    $("login-error").classList.remove("hidden");
  }
});

$("btn-logout").addEventListener("click", async () => {
  try {
    await apiFetch("/auth/logout", { method: "POST" });
  } catch {}
  clearAuth();
});

// ── Mobile Nav & Admin Tab Switching ───────────────────────────────────
$("mobile-menu-btn").addEventListener("click", () => {
  const nav = state.token ? $("admin-nav") : $("public-nav");
  nav.classList.toggle("open");
});

document.querySelectorAll("#admin-nav .nav-link").forEach((btn) => {
  btn.addEventListener("click", () => {
    $("admin-nav").classList.remove("open");
    switchAdminTab(btn.dataset.tab);
  });
});

function switchAdminTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll("#admin-nav .nav-link").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".admin-tab").forEach((s) => s.classList.toggle("hidden", s.id !== `tab-${tab}`));
  if (tab === "overview") loadOverview();
  if (tab === "model") loadModelTab();
  if (tab === "alerts") loadAlertsTab();
  if (tab === "history") loadHistoryTab();
  if (tab === "quality") loadQualityTab();
  if (tab === "admin") loadAdminTab();
}

// ── Chart.js Helper ────────────────────────────────────────────────────
function renderChart(id, config) {
  if (!window.Chart) return;
  if (state.charts[id]) state.charts[id].destroy();
  const ctx = $(id).getContext("2d");
  state.charts[id] = new Chart(ctx, config);
}

// ── TAB: OVERVIEW ──────────────────────────────────────────────────────
function periodQuery() {
  const days = $("ov-period").value;
  if (!days) return "";
  const d = new Date(Date.now() - Number(days) * 86400000).toISOString().slice(0, 19);
  return `?date_from=${encodeURIComponent(d)}`;
}

async function loadOverview() {
  const pq = periodQuery();
  const [sum, byClass, tl, hr, top, events] = await Promise.all([
    apiFetch("/stats/summary"),
    apiFetch(`/stats/by-class${pq}`),
    apiFetch(`/stats/timeline${pq}`),
    apiFetch(`/stats/hourly${pq}`),
    apiFetch("/stats/top-media?limit=7"),
    apiFetch("/events?limit=6"),
  ]);
  const nEv = tl.reduce((a, t) => a + t.events, 0);
  const nDet = tl.reduce((a, t) => a + t.detections, 0);
  const kpis = [
    [t("stat_images"), nEv, t("kpi_period")],
    [t("stat_objects"), nDet, `≈ ${(nDet / Math.max(nEv, 1)).toFixed(1)}`],
    [t("stat_conf"), `${Math.round((sum.avg_confidence || 0) * 100)}%`, t("kpi_global")],
    [t("kpi_open_alerts"), sum.open_alerts, t("kpi_new_status")],
    [t("kpi_quarantine"), sum.quarantined, t("kpi_pending")],
    [t("kpi_taco"), sum.annotated_images, t("kpi_refs")],
  ];
  $("ov-kpis").innerHTML = kpis
    .map(([l, v, s]) => `<div class="kpi-card"><span>${l}</span><strong>${v}</strong><small>${s}</small></div>`)
    .join("");

  renderChart("chart-by-class", {
    type: "doughnut",
    data: {
      labels: byClass.map((c) => CLASS_LABELS[c.class] || c.class),
      datasets: [{ data: byClass.map((c) => c.count), backgroundColor: byClass.map((c) => CLASS_COLORS[c.class] || "#64748b") }],
    },
    options: { responsive: true, maintainAspectRatio: false, cutout: "62%" },
  });

  renderChart("chart-timeline", {
    type: "bar",
    data: {
      labels: tl.map((tItem) => tItem.date),
      datasets: [
        { type: "line", label: t("stat_objects"), data: tl.map((tItem) => tItem.detections), borderColor: "#059669", tension: 0.3 },
        { type: "bar", label: t("stat_images"), data: tl.map((tItem) => tItem.events), backgroundColor: "rgba(37,99,235,0.65)" },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });

  renderChart("chart-hourly", {
    type: "bar",
    data: {
      labels: hr.map((h) => `${h.hour}h`),
      datasets: [{ label: t("th_dets"), data: hr.map((h) => h.detections), backgroundColor: "#1d4ed8" }],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });

  renderChart("chart-top-media", {
    type: "bar",
    data: {
      labels: top.map((m) => m.media_id),
      datasets: [{ label: t("th_objects"), data: top.map((m) => m.detections), backgroundColor: "#0d9488" }],
    },
    options: { indexAxis: "y", responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });

  $("ov-live-feed").innerHTML = (events.items || [])
    .map(
      (e) =>
        `<div class="feed-item"><strong>${e.media_id}</strong> · ${e.detection_count} objet(s) ` +
        `${e.alert_triggered ? '<span class="mode-badge" style="background:#ffe4e6;color:#be123c;">ALERTE</span>' : ""}` +
        `<small>${e.processed_at.slice(0, 16).replace("T", " ")} · ${e.model_version}</small></div>`
    )
    .join("");
}
$("ov-period").addEventListener("change", loadOverview);
$("ov-refresh").addEventListener("click", loadOverview);

// ── TAB: MODEL ─────────────────────────────────────────────────────────
async function loadModelTab() {
  const [met, cm, dist] = await Promise.all([
    apiFetch("/model/metrics"),
    apiFetch("/stats/class-metrics"),
    apiFetch("/stats/confidence-distribution"),
  ]);
  const names = Object.keys(met.models || {});
  const last = met.models?.[names[names.length - 1]] || {};
  $("model-demo-badge").textContent = met.demo ? "Valeurs DEMO (metrics.json absent)" : "Métriques réelles";
  $("mdl-kpis").innerHTML = [
    ["mAP@50", (last.mAP50 || 0).toFixed(2)],
    ["mAP@50-95", (last.mAP50_95 || 0).toFixed(2)],
    [t("kpi_precision"), (last.precision || 0).toFixed(2)],
    [t("kpi_recall"), (last.recall || 0).toFixed(2)],
    ["F1-score", (last.f1 || 0).toFixed(2)],
  ]
    .map(([l, v]) => `<div class="kpi-card"><span>${l}</span><strong>${v}</strong></div>`)
    .join("");

  renderChart("chart-mdl-cmp", {
    type: "bar",
    data: {
      labels: ["mAP@50", "mAP@50-95", t("kpi_precision"), t("kpi_recall"), "F1"],
      datasets: names.map((n, idx) => ({
        label: n,
        data: [met.models[n].mAP50, met.models[n].mAP50_95, met.models[n].precision, met.models[n].recall, met.models[n].f1],
        backgroundColor: idx === 0 ? "#64748b" : "#1d4ed8",
      })),
    },
    options: { responsive: true, maintainAspectRatio: false, scales: { y: { min: 0, max: 1 } } },
  });

  const bins = {};
  dist.forEach((d) => {
    const k = `${Math.round(d.bin_start * 100)}-${Math.round(d.bin_end * 100)}%`;
    bins[k] = (bins[k] || 0) + d.count;
  });
  renderChart("chart-conf-dist", {
    type: "bar",
    data: { labels: Object.keys(bins), datasets: [{ label: t("th_dets"), data: Object.values(bins), backgroundColor: "#059669" }] },
    options: { responsive: true, maintainAspectRatio: false },
  });

  $("mdl-class-table").innerHTML =
    `<thead><tr><th>${t("th_class")}</th><th>${t("th_dets")}</th><th>${t("th_avg_conf")}</th><th>${t("th_std")}</th><th>Min</th><th>Max</th><th>${t("th_area")}</th></tr></thead>` +
    `<tbody>${cm
      .map(
        (r) =>
          `<tr><td>${CLASS_LABELS[r.class] || r.class}</td><td>${r.count}</td><td>${(r.mean_confidence * 100).toFixed(1)}%</td>` +
          `<td>${r.std_confidence.toFixed(3)}</td><td>${r.min_confidence.toFixed(2)}</td><td>${r.max_confidence.toFixed(2)}</td><td>${Math.round(r.avg_area)} px²</td></tr>`
      )
      .join("")}</tbody>`;
}

// ── TAB: ALERTS ────────────────────────────────────────────────────────
async function loadAlertsTab() {
  const status = $("al-status").value;
  const sev = $("al-sev").value;
  const rule = $("al-rule").value;
  const q = new URLSearchParams({ status, limit: 60 });
  if (sev) q.set("severity", sev);
  if (rule) q.set("rule", rule);

  const [allOpen, shown] = await Promise.all([apiFetch("/alerts?status=nouvelle&limit=500"), apiFetch(`/alerts?${q}`)]);
  const openItems = allOpen.items || [];
  $("al-kpis").innerHTML = [
    [t("kpi_open"), openItems.length],
    [t("kpi_crit"), openItems.filter((a) => a.severity === "critical").length],
    [t("kpi_warn"), openItems.filter((a) => a.severity === "warning").length],
    [t("kpi_info"), openItems.filter((a) => a.severity === "info").length],
  ]
    .map(([l, v]) => `<div class="kpi-card"><span>${l}</span><strong>${v}</strong></div>`)
    .join("");

  $("al-list").innerHTML = (shown.items || []).length
    ? shown.items
        .map(
          (a) =>
            `<div class="alert-row ${a.severity}"><div><strong>${a.rule}</strong> · <span class="muted">${a.severity}</span><br/>${a.message}` +
            `<br/><small class="muted">${a.event_id} · ${a.media_id} · ${a.created_at.slice(0, 16).replace("T", " ")}</small></div>` +
            `${
              status === "nouvelle"
                ? `<div class="toolbar"><button class="btn-primary btn-xs" onclick="ackAlert('${a.alert_id}')">${t("btn_ack")}</button>` +
                  `<button class="btn-outline btn-xs" onclick="fpAlert('${a.alert_id}')">${t("btn_fp")}</button></div>`
                : ""
            }</div>`
        )
        .join("")
    : `<div class="card muted">${t("no_alerts")}</div>`;
}
window.ackAlert = async (id) => {
  await apiFetch(`/alerts/${id}/ack`, { method: "PATCH" });
  loadAlertsTab();
};
window.fpAlert = async (id) => {
  await apiFetch(`/alerts/${id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "faux_positif" }),
  });
  loadAlertsTab();
};
$("al-status").addEventListener("change", loadAlertsTab);
$("al-sev").addEventListener("change", loadAlertsTab);
$("al-rule").addEventListener("change", loadAlertsTab);
$("al-ack-all").addEventListener("click", async () => {
  await apiFetch("/alerts/ack-all", { method: "POST" });
  loadAlertsTab();
});
$("al-export-csv").addEventListener("click", () => {
  window.open(`/export/alerts.csv?status=${encodeURIComponent($("al-status").value)}`, "_blank");
});

// ── TAB: HISTORY ───────────────────────────────────────────────────────
function histParams(includePaging = true) {
  const q = new URLSearchParams();
  if ($("hist-cls").value) q.set("class", $("hist-cls").value);
  if ($("hist-conf").value) q.set("min_confidence", $("hist-conf").value);
  if ($("hist-media").value.trim()) q.set("media_id", $("hist-media").value.trim());
  if ($("hist-batch").value.trim()) q.set("batch_id", $("hist-batch").value.trim());
  if ($("hist-alert").value) q.set("alert_only", $("hist-alert").value);
  if (includePaging) {
    q.set("skip", state.histSkip);
    q.set("limit", state.histLimit);
  }
  return q;
}

async function loadHistoryTab() {
  const data = await apiFetch(`/events?${histParams(true)}`);
  $("hist-total").textContent = `${data.total} évènement(s)`;
  $("hist-page-info").textContent = `Page ${Math.floor(state.histSkip / state.histLimit) + 1}`;
  const items = data.items || [];
  $("hist-table").innerHTML =
    `<thead><tr><th>${t("th_event")}</th><th>${t("th_image")}</th><th>${t("th_objects")}</th><th>${t("th_review")}</th><th>${t("th_alert")}</th></tr></thead>` +
    `<tbody>${items
      .map(
        (e, i) =>
          `<tr data-idx="${i}"><td>${e.event_id}</td><td>${e.media_id}</td><td>${e.detection_count}</td>` +
          `<td>${e.review?.status || "—"}</td><td>${e.alert_triggered ? t("yes") : "—"}</td></tr>`
      )
      .join("")}</tbody>`;
  $("hist-table").querySelectorAll("tbody tr").forEach((tr) => {
    tr.addEventListener("click", () => selectHistoryEvent(items[Number(tr.dataset.idx)]));
  });
}

function selectHistoryEvent(ev) {
  state.selectedEvent = ev;
  $("hist-detail-sub").textContent = `${ev.event_id} · ${ev.media_id} · ${ev.model_version}`;
  $("hist-review-box").classList.remove("hidden");
  const c = $("hist-canvas");
  const dets = ev.detections || [];
  const W = Math.max(600, ...dets.map((d) => d.bbox.x + d.bbox.width + 20));
  const H = Math.max(400, ...dets.map((d) => d.bbox.y + d.bbox.height + 20));
  c.width = W;
  c.height = H;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#f1f5f9";
  ctx.fillRect(0, 0, W, H);
  dets.forEach((d) => {
    const col = CLASS_COLORS[d.class] || "#334155";
    ctx.strokeStyle = col;
    ctx.lineWidth = 3;
    ctx.strokeRect(d.bbox.x, d.bbox.y, d.bbox.width, d.bbox.height);
    ctx.fillStyle = col;
    ctx.font = "bold 13px Segoe UI, sans-serif";
    ctx.fillText(`${CLASS_LABELS[d.class] || d.class} ${Math.round(d.confidence * 100)}%`, d.bbox.x + 4, Math.max(16, d.bbox.y - 4));
  });
}

$("hist-apply").addEventListener("click", () => {
  state.histSkip = 0;
  loadHistoryTab();
});
$("hist-prev").addEventListener("click", () => {
  state.histSkip = Math.max(0, state.histSkip - state.histLimit);
  loadHistoryTab();
});
$("hist-next").addEventListener("click", () => {
  state.histSkip += state.histLimit;
  loadHistoryTab();
});
$("hist-export-csv").addEventListener("click", () => {
  window.open(`/export/events.csv?${histParams(false)}`, "_blank");
});
$("rev-submit").addEventListener("click", async () => {
  if (!state.selectedEvent) return;
  await apiFetch(`/events/${state.selectedEvent.event_id}/review`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      reviewer: state.user?.username || "admin",
      status: $("rev-status").value,
      comment: $("rev-comment").value.trim() || null,
    }),
  });
  $("rev-comment").value = "";
  loadHistoryTab();
});
$("hist-delete-btn").addEventListener("click", async () => {
  if (!state.selectedEvent) return;
  await apiFetch(`/events/${state.selectedEvent.event_id}?soft=true`, { method: "DELETE" });
  $("hist-review-box").classList.add("hidden");
  loadHistoryTab();
});

// ── TAB: QUALITY ───────────────────────────────────────────────────────
async function loadQualityTab() {
  const lv = $("qual-log-level").value;
  const [sum, cons, q, logs] = await Promise.all([
    apiFetch("/stats/summary"),
    apiFetch("/stats/consistency"),
    apiFetch("/quarantine?limit=30"),
    apiFetch(`/logs?limit=50${lv ? `&level=${lv}` : ""}`),
  ]);
  const validRate = sum.events / Math.max(sum.events + sum.quarantined, 1);
  $("qual-kpis").innerHTML = [
    [t("kpi_valid_rate"), `${(validRate * 100).toFixed(1)}%`],
    [t("kpi_quarantine"), sum.quarantined],
    [t("kpi_taco"), sum.annotated_images],
    [t("kpi_coverage"), `${Math.round((cons.coverage || 0) * 100)}%`],
    [t("kpi_mismatch"), (cons.detection_count_mismatch || []).length],
  ]
    .map(([l, v]) => `<div class="kpi-card"><span>${l}</span><strong>${v}</strong></div>`)
    .join("");

  $("qual-quarantine-list").innerHTML = (q.items || []).length
    ? q.items
        .map(
          (it) =>
            `<div class="alert-row"><div><strong>${it.payload?.event_id || "—"}</strong><br/><small class="muted">${it.reason.slice(0, 160)}</small></div>` +
            `<div class="toolbar"><button class="btn-primary btn-xs" onclick="retryQ('${it.id}')">${t("btn_retry")}</button>` +
            `<button class="btn-outline btn-xs" onclick="discardQ('${it.id}')">${t("btn_discard")}</button></div></div>`
        )
        .join("")
    : `<div class="muted">${t("q_empty")}</div>`;

  $("qual-logs-table").innerHTML =
    `<thead><tr><th>${t("th_date")}</th><th>${t("th_level")}</th><th>${t("th_message")}</th></tr></thead>` +
    `<tbody>${(logs.items || []).map((l) => `<tr><td>${l.timestamp.slice(11, 19)}</td><td>${l.level}</td><td>${l.message}</td></tr>`).join("")}</tbody>`;
}
window.retryQ = async (id) => {
  await apiFetch(`/quarantine/${id}/retry`, { method: "POST" });
  loadQualityTab();
};
window.discardQ = async (id) => {
  await apiFetch(`/quarantine/${id}/discard`, { method: "POST" });
  loadQualityTab();
};
$("qual-log-level").addEventListener("change", loadQualityTab);

// ── TAB: DETECT (ADMIN) ────────────────────────────────────────────────
$("adm-file-input").addEventListener("change", (e) => {
  const f = e.target.files[0];
  if (!f) return;
  state.admBlob = f;
  $("adm-file-label").textContent = f.name;
  $("adm-btn-predict").disabled = false;
});
$("adm-btn-sample").addEventListener("click", async () => {
  state.admBlob = await makeSampleBlob(Math.floor(Math.random() * 50));
  $("adm-file-label").textContent = "essai_admin.png";
  $("adm-btn-predict").disabled = false;
});
$("adm-btn-predict").addEventListener("click", async () => {
  if (!state.admBlob) return;
  const fd = new FormData();
  fd.append("file", state.admBlob, "image.png");
  const res = await apiFetch("/predict", { method: "POST", body: fd });
  drawDetectionsOnCanvas($("adm-canvas"), state.admBlob, res.event.detections || [], res.model?.mock);
  $("adm-result-meta").textContent = `${res.event.event_id} · Alertes : ${(res.storage?.alerts || []).join(", ") || "aucune"}`;
  renderDetChips($("adm-det-list"), res.event.detections || []);
});
$("adm-btn-video").addEventListener("click", async () => {
  const mediaId = `VID_ADM_${Date.now().toString().slice(-4)}`;
  let res = null, blob = null;
  for (let i = 0; i < 4; i++) {
    blob = await makeSampleBlob(i);
    const fd = new FormData();
    fd.append("file", blob, `f_${i}.png`);
    res = await apiFetch(`/predict?media_id=${mediaId}&media_type=video&frame_index=${i}`, { method: "POST", body: fd });
  }
  if (res && blob) {
    drawDetectionsOnCanvas($("adm-canvas"), blob, res.event.detections || [], res.model?.mock);
    $("adm-result-meta").textContent = `Séquence ${mediaId} · Alertes : ${(res.storage?.alerts || []).join(", ") || "aucune"}`;
    renderDetChips($("adm-det-list"), res.event.detections || []);
  }
});

// ── TAB: ADMIN ─────────────────────────────────────────────────────────
async function loadAdminTab() {
  const [st, rec, contract] = await Promise.all([
    apiFetch("/integration/status"),
    apiFetch("/integration/reconcile"),
    apiFetch("/integration/contract"),
  ]);
  $("adm-integ-out").textContent = JSON.stringify({ status: st, reconcile: rec }, null, 2);
  if (!$("adm-json-input").value.trim()) {
    $("adm-json-input").value = JSON.stringify(contract.sample_frame_event, null, 2);
  }
}
$("adm-seed-btn").addEventListener("click", async () => {
  const r = await apiFetch("/admin/seed?n=60", { method: "POST" });
  $("adm-action-msg").textContent = `Démo chargée : ${r.inserted} insérés, ${r.quarantined} quarantaine.`;
});
$("adm-sim-btn").addEventListener("click", async () => {
  const r = await apiFetch("/admin/simulate?n=10", { method: "POST" });
  $("adm-action-msg").textContent = `Simulation : ${r.inserted} évènements ajoutés.`;
});
$("adm-backup-btn").addEventListener("click", async () => {
  const r = await apiFetch("/admin/backup", { method: "POST" });
  $("adm-backup-out").classList.remove("hidden");
  $("adm-backup-out").textContent = JSON.stringify(r, null, 2);
});
$("adm-migrate-btn").addEventListener("click", async () => {
  const r = await apiFetch("/admin/migrate-schema", { method: "POST" });
  $("adm-backup-out").classList.remove("hidden");
  $("adm-backup-out").textContent = JSON.stringify(r, null, 2);
});
$("adm-send-json").addEventListener("click", async () => {
  try {
    const payload = JSON.parse($("adm-json-input").value);
    const r = await apiFetch("/events", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    $("adm-json-status").textContent = `OK : ${JSON.stringify(r)}`;
  } catch (err) {
    $("adm-json-status").textContent = `Erreur : ${err.message}`;
  }
});

document.querySelectorAll(".lang-btn").forEach((btn) => {
  btn.addEventListener("click", () => setLanguage(btn.dataset.lang));
});
setTheme(state.theme);
setLanguage(state.lang);
init();
