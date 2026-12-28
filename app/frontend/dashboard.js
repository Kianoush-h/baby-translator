// Dashboard: gauges, meters, charts and the friendly controls, drawn over the same element ids
// that app.js and features.js write to. app.js calls dash.update(result) once a second and
// dash.status(state) when the connection changes; everything else here reacts to the DOM
// (the episode list, the confirmation panel, the context inputs). GSAP (vendor/gsap.min.js)
// drives the motion when it is present; without it, or under prefers-reduced-motion, every
// value jumps straight to its end state and the page behaves the same.
(() => {
  const el = (id) => document.getElementById(id);
  const G = window.gsap || null;
  const REASONS = ["hungry", "tired", "discomfort", "pain", "burping", "lonely"];
  const HISTORY = 30;
  const DB_FLOOR = -80;

  // ---- motion ------------------------------------------------------------------
  // `motion` is 1 normally and 0 under prefers-reduced-motion: durations multiply by it.
  let motion = 1;
  if (G && G.matchMedia) {
    G.matchMedia().add("(prefers-reduced-motion: reduce)", () => { motion = 0; return () => { motion = 1; }; });
  } else if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) {
    motion = 0;
  }

  // Tween `vars` on a DOM element or a plain object; without GSAP the end values are applied at once.
  function tween(target, vars, seconds) {
    if (G && motion) return G.to(target, Object.assign({ duration: seconds * motion, ease: "power2.out", overwrite: "auto" }, vars));
    settle(target, vars);
    return null;
  }

  function settle(target, vars) {
    const skip = new Set(["duration", "ease", "overwrite", "onUpdate", "onComplete", "stagger", "delay", "repeat", "yoyo"]);
    for (const [key, value] of Object.entries(vars)) {
      if (skip.has(key)) continue;
      if (key === "attr") { for (const [a, v] of Object.entries(value)) target.setAttribute(a, v); continue; }
      if (target instanceof Element) {
        if (key === "autoAlpha") { target.style.opacity = value; target.style.visibility = value ? "visible" : "hidden"; }
        else if (key === "y") target.style.transform = value ? `translateY(${value}px)` : "";
        else if (key === "scaleX") target.style.transform = `scaleX(${value})`;
        else if (key === "opacity") target.style.opacity = value;
        else target.style[key] = value;
      } else {
        target[key] = value;
      }
    }
    if (vars.onUpdate) vars.onUpdate();
    if (vars.onComplete) vars.onComplete();
  }

  // A number that counts towards its new value.
  function counter(node, options = {}) {
    const state = { v: 0 };
    const digits = options.digits || 0;
    const format = options.format || ((v) => v.toFixed(digits));
    return {
      set(value, seconds = 0.35) {
        tween(state, { v: value, onUpdate: () => { node.textContent = format(state.v); } }, seconds);
      },
    };
  }

  const theme = () => getComputedStyle(document.documentElement);
  const colour = (name) => theme().getPropertyValue(name).trim();

  // ---- status pill ---------------------------------------------------------------------------
  const WORDS = { off: "Off", asking: "Asking", connecting: "Connecting", listening: "Listening", reconnecting: "Reconnecting", error: "Problem" };
  function status(state, word) {
    const pill = el("status-pill");
    if (!pill) return;
    pill.dataset.state = state;
    el("status-word").textContent = word || WORDS[state] || state;
    if (state !== "listening") setCrying(null);
  }

  // ---- crying ring ---------------------------------------------------------------------------------
  const ring = document.querySelector("#card-cry .ring");
  const cryArc = el("cry-arc");
  const cryPct = counter(el("cry-pct"), { format: (v) => `${Math.round(v)}%` });
  let pulse = null;
  let wasCrying = false;

  function setCrying(a) {
    if (!ring) return;
    if (!a) {                                       // stopped or idle: ring empty, pulse off
      ring.dataset.state = "quiet";
      delete ring.dataset.mood;
      tween(cryArc, { attr: { "stroke-dashoffset": 100 } }, 0.4);
      stopPulse();
      wasCrying = false;
      return;
    }
    const pct = Math.max(0, Math.min(100, Math.round(a.cry_prob * 100)));
    ring.dataset.state = a.crying ? "crying" : a.level_db < -50 ? "quiet" : "sound";
    if (a.crying) ring.dataset.mood = a.mood || "fussy"; else delete ring.dataset.mood;
    tween(cryArc, { attr: { "stroke-dashoffset": 100 - pct } }, 0.4);
    cryPct.set(pct);
    if (a.crying && !wasCrying) startPulse();
    if (!a.crying && wasCrying) stopPulse();
    wasCrying = !!a.crying;
  }

  // The only repeating animation on the page: a ring that breathes while a cry is being detected.
  function startPulse() {
    const node = ring.querySelector(".ring-pulse");
    if (!node) return;
    if (!G || !motion) { node.style.opacity = "0.5"; return; }
    stopPulse();
    pulse = G.fromTo(node, { attr: { r: 52 }, opacity: 0.55 }, { attr: { r: 60 }, opacity: 0, duration: 1.4, ease: "power1.out", repeat: -1 });
  }
  function stopPulse() {
    const node = ring && ring.querySelector(".ring-pulse");
    if (pulse) { pulse.kill(); pulse = null; }
    if (node) { node.style.opacity = "0"; node.setAttribute("r", "56"); }
  }

  // ---- intensity arc --------------------------------------------------------------------------------
  const stressArc = el("stress-bar");
  const stressNum = counter(el("stress"));
  function setStress(value) {
    const v = Math.max(0, Math.min(100, Number(value) || 0));
    tween(stressArc, { attr: { "stroke-dashoffset": 100 - v } }, 0.4);
    stressNum.set(v);
  }

  // ---- mood scale -------------------------------------------------------------------------------------
  const scale = document.querySelector("#card-mood .scale");
  const marker = el("mood-marker");
  const moodValue = el("mood");
  const moodPos = { p: 1 / 6 };
  const MOOD_AT = { calm: 1 / 6, fussy: 1 / 2, distressed: 5 / 6 };
  function setMood(mood) {
    const key = MOOD_AT[mood] !== undefined ? mood : "calm";
    if (scale) scale.dataset.mood = key;
    if (moodValue) moodValue.dataset.mood = key;
    tween(moodPos, { p: MOOD_AT[key], onUpdate: () => { if (marker) marker.style.left = `${moodPos.p * 100}%`; } }, 0.35);
  }

  // ---- best-guess bars ------------------------------------------------------------------------------
  const bars = {};
  for (const li of document.querySelectorAll("#need-bars li")) bars[li.dataset.key] = { li, fill: li.querySelector(".fill"), v: li.querySelector(".v"), n: 0 };
  // The highlighted bar is the server's own guess (`need`), so a flat tie shows no favourite.
  function setDistribution(dist, need) {
    const entries = REASONS.map((k) => [k, dist && dist[k] ? Number(dist[k]) : 0]);
    const top = need || "";
    for (const [key, p] of entries) {
      const bar = bars[key];
      if (!bar) continue;
      const pct = Math.round(p * 100);
      bar.li.classList.toggle("top", key === top && pct > 0);
      tween(bar.fill, { scaleX: p, transformOrigin: "left center" }, 0.35);
      bar.v.textContent = dist && Object.keys(dist).length ? `${pct}%` : "—";
    }
  }

  // ---- level meter and 30 s chart --------------------------------------------------------------------
  // One value per second; the newest point slides in from the right over 350 ms.
  const levels = [];
  const history = [];
  const slide = { shift: 0 };
  const meter = el("level-meter");
  const chart = el("chart");
  const levelNow = el("level-now");
  const levelHint = el("level-hint");
  const chartSummary = el("chart-summary");
  let listening = false;

  function fitCanvas(canvas) {
    if (!canvas) return null;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    if (!rect.width) return null;
    const w = Math.round(rect.width * dpr), h = Math.round(rect.height * dpr);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    return { ctx: canvas.getContext("2d"), w, h, dpr };
  }

  function drawMeter() {
    const c = fitCanvas(meter);
    if (!c) return;
    const { ctx, w, h, dpr } = c;
    ctx.clearRect(0, 0, w, h);
    const n = HISTORY;
    const step = w / n;
    const barW = Math.max(2 * dpr, step * 0.55);
    const mid = h / 2;
    ctx.fillStyle = colour("--primary");
    levels.forEach((db, i) => {
      const age = levels.length - 1 - i + slide.shift;       // 0 = newest
      const x = w - (age + 0.5) * step;
      if (x < -barW) return;
      const level = Math.max(0, Math.min(1, (db - DB_FLOOR) / -DB_FLOOR));
      const half = Math.max(1.5 * dpr, level * (h / 2 - 4 * dpr));
      ctx.globalAlpha = i === levels.length - 1 ? 1 : 0.75;
      roundRect(ctx, x - barW / 2, mid - half, barW, half * 2, barW / 2);
      ctx.fill();
    });
    ctx.globalAlpha = 1;
    // quiet line at -50 dBFS: the level under which nothing is judged
    const qy = mid - ((-50 - DB_FLOOR) / -DB_FLOOR) * (h / 2 - 4 * dpr);
    ctx.strokeStyle = colour("--border");
    ctx.setLineDash([3 * dpr, 3 * dpr]);
    ctx.lineWidth = dpr;
    ctx.beginPath(); ctx.moveTo(0, qy); ctx.lineTo(w, qy); ctx.moveTo(0, h - qy); ctx.lineTo(w, h - qy); ctx.stroke();
    ctx.setLineDash([]);
  }

  function roundRect(ctx, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawChart() {
    const c = fitCanvas(chart);
    if (!c) return;
    const { ctx, w, h, dpr } = c;
    ctx.clearRect(0, 0, w, h);
    const pad = 4 * dpr;
    const plotH = h - 2 * pad;
    const step = w / (HISTORY - 1);
    const y = (v) => h - pad - Math.max(0, Math.min(1, v)) * plotH;
    const x = (i) => w - (history.length - 1 - i + slide.shift) * step;
    // gridlines at 25, 50 and 75 percent
    ctx.strokeStyle = colour("--line");
    ctx.lineWidth = dpr;
    for (const g of [0.25, 0.5, 0.75]) { ctx.beginPath(); ctx.moveTo(0, y(g)); ctx.lineTo(w, y(g)); ctx.stroke(); }
    if (!history.length) return;
    // cry probability: filled area with a solid edge
    const cry = colour("--primary");
    ctx.beginPath();
    history.forEach((p, i) => (i === 0 ? ctx.moveTo(x(i), y(p.cry)) : ctx.lineTo(x(i), y(p.cry))));
    ctx.lineTo(x(history.length - 1), h - pad);
    ctx.lineTo(x(0), h - pad);
    ctx.closePath();
    ctx.globalAlpha = 0.28;
    ctx.fillStyle = cry;
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.strokeStyle = cry;
    ctx.lineWidth = 2 * dpr;
    ctx.lineJoin = "round";
    ctx.beginPath();
    history.forEach((p, i) => (i === 0 ? ctx.moveTo(x(i), y(p.cry)) : ctx.lineTo(x(i), y(p.cry))));
    ctx.stroke();
    // intensity: dashed line in the ink colour, so the two series differ in style and not only in colour
    ctx.strokeStyle = colour("--fg");
    ctx.setLineDash([6 * dpr, 4 * dpr]);
    ctx.beginPath();
    history.forEach((p, i) => (i === 0 ? ctx.moveTo(x(i), y(p.stress)) : ctx.lineTo(x(i), y(p.stress))));
    ctx.stroke();
    ctx.setLineDash([]);
  }

  function drawAll() { drawMeter(); drawChart(); }

  function pushPoint(a) {
    levels.push(Number(a.level_db));
    if (levels.length > HISTORY) levels.shift();
    history.push({ cry: a.cry_prob, stress: a.stress / 100 });
    if (history.length > HISTORY) history.shift();
    slide.shift = 1;
    tween(slide, { shift: 0, ease: "power2.out", onUpdate: drawAll }, 0.35);
    if (levelNow) levelNow.textContent = `${Math.round(a.level_db)}`;
    if (levelHint) levelHint.textContent = a.level_db < -50 ? "Quiet room: under -50 dBFS nothing is judged." : "Sound is reaching the microphone. The dashed lines mark the quiet threshold.";
    if (chartSummary) {
      const peakCry = Math.round(Math.max(...history.map((p) => p.cry)) * 100);
      const peakStress = Math.round(Math.max(...history.map((p) => p.stress)) * 100);
      chartSummary.textContent = `Cry probability now ${Math.round(a.cry_prob * 100)}%, highest ${peakCry}% in the last ${history.length} s. Intensity now ${a.stress}, highest ${peakStress}.`;
    }
  }

  // ---- today: stat tiles -----------------------------------------------------------------------------
  const statCount = counter(el("stat-count"));
  const statMinutes = counter(el("stat-minutes"), { format: (v) => (v >= 10 ? Math.round(v) : (Math.round(v * 10) / 10)).toString() });
  const statAvg = counter(el("stat-avg"));
  function today(summary) {
    if (!summary) return;
    statCount.set(summary.count || 0);
    statMinutes.set(Number(summary.crying_minutes) || 0);
    statAvg.set(Number(summary.avg_stress) || 0);
  }
  document.addEventListener("bt:message", (event) => {
    const d = event.detail;
    if (d && d.summary && (d.episodes || d.feedback)) today(d.summary);
  });
  fetch("api/episodes", { headers: typeof AUTH_HEADERS !== "undefined" ? AUTH_HEADERS : {} })
    .then((r) => (r.ok ? r.json() : null)).then((b) => { if (b) today(b.summary); }).catch(() => {});

  // ---- today: timeline rows (features.js builds them; the peak bar and the entrance are added here) --
  const episodes = el("episodes");
  if (episodes && typeof MutationObserver !== "undefined") {
    new MutationObserver((records) => {
      const added = [];
      for (const r of records) for (const node of r.addedNodes) if (node.nodeType === 1 && node.tagName === "LI") added.push(node);
      if (!added.length) return;
      for (const li of added) {
        const b = li.querySelector(".peak b");
        const peak = b ? Number(b.textContent) : 0;
        li.style.setProperty("--peak", String(Math.max(0, Math.min(100, peak || 0))));
      }
      if (G && motion) G.from(added.slice(0, 12), { autoAlpha: 0, y: 8, duration: 0.3, ease: "power2.out", stagger: 0.04, clearProps: "transform,opacity,visibility" });
    }).observe(episodes, { childList: true });
  }

  // ---- confirmation panel: slides in when features.js shows it ------------------------------------------
  const panel = el("feedback");
  if (panel && typeof MutationObserver !== "undefined") {
    new MutationObserver(() => {
      if (panel.hidden) return;
      if (G && motion) G.fromTo(panel, { autoAlpha: 0, y: 12 }, { autoAlpha: 1, y: 0, duration: 0.3, ease: "power2.out", clearProps: "transform,opacity,visibility" });
    }).observe(panel, { attributes: true, attributeFilter: ["hidden"] });
  }

  // ---- about your baby: stepper, "x h ago" on the moment tiles --------------------------------------
  const age = el("age_months");
  for (const b of document.querySelectorAll(".stepper .step")) {
    b.addEventListener("click", () => {
      if (!age) return;
      const step = Number(b.dataset.step);
      // An empty field: plus starts at one month, minus leaves it empty.
      if (age.value === "") {
        if (step <= 0) return;
        age.value = "1";
      } else {
        age.value = String(Math.max(0, Math.min(36, Math.round((Number(age.value) + step) * 2) / 2)));
      }
      age.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  function agoText(hours) {
    if (hours === null || hours === undefined || hours === "" || !isFinite(Number(hours))) return "";
    const h = Number(hours);
    if (h < 1) return `${Math.round(h * 60)} min ago`;
    return `${Math.round(h * 10) / 10} h ago`;
  }
  function refreshAgo() {
    const v = (id) => { const n = el(id); return n && n.value !== "" ? Number(n.value) : null; };
    const asleep = el("asleep") && el("asleep").checked;
    const set = (key, text) => { const n = document.querySelector(`.ago[data-ago="${key}"]`); if (n) n.textContent = text; };
    set("fed", agoText(v("hours_since_feed")));
    set("diaper", agoText(v("hours_since_diaper")));
    const awake = v("hours_awake");
    set("slept", asleep ? "asleep now" : "");
    set("woke", asleep ? "" : awake === null ? "" : awake < 1 ? `awake ${Math.round(awake * 60)} min` : `awake ${Math.round(awake * 10) / 10} h`);
  }
  for (const b of document.querySelectorAll(".moments button")) b.addEventListener("click", () => setTimeout(refreshAgo, 0));
  for (const id of ["hours_since_feed", "hours_awake", "hours_since_diaper", "asleep"]) {
    const n = el(id);
    if (n) n.addEventListener("change", () => setTimeout(refreshAgo, 0));
  }
  setTimeout(refreshAgo, 0);
  setInterval(refreshAgo, 15000);

  // ---- redraw on resize and theme change ---------------------------------------------------------
  if (typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(drawAll);
    if (meter) ro.observe(meter);
    if (chart) ro.observe(chart);
  } else {
    window.addEventListener("resize", drawAll);
  }
  if (window.matchMedia) matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => setTimeout(drawAll, 0));
  setTimeout(drawAll, 0);

  // ---- public surface for app.js -------------------------------------------------------------------
  window.dash = {
    update(a) {
      listening = true;
      setCrying(a);
      setStress(a.stress);
      setMood(a.mood);
      setDistribution(a.need_dist, a.crying ? a.need : null);
      pushPoint(a);
    },
    status,
    stopped() {
      listening = false;
      setCrying(null);
      if (levelNow) levelNow.textContent = "—";
      // the verdict follows the empty ring, so "Yes" never stays on screen after listening ends
      if (el("crying")) el("crying").textContent = "No";
      if (el("cry-pct")) el("cry-pct").textContent = "0%";
      if (el("cry-hint")) el("cry-hint").textContent = "Listening stopped";
    },
    today,
    refreshAgo,
    redraw: drawAll,
  };
})();
