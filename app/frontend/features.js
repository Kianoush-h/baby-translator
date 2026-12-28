// Features on top of app.js: today's cry episodes, context moments, alerts,
// export and episode-tied confirmations. Listens to the "bt:message" event that
// app.js fires for every server message, and only touches its own elements.
(() => {
  const el = (id) => document.getElementById(id);
  const name = (key) => (typeof label === "function" ? label(key) : key);

  // ---- today: episodes and daily summary -----------------------------------
  const today = { list: el("episodes"), summary: el("today-summary"), open: null };

  function timeOf(iso) {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function duration(seconds) {
    const s = Math.round(seconds);
    if (s < 60) return `${s} s`;
    const m = Math.floor(s / 60);
    return s % 60 ? `${m} min ${s % 60} s` : `${m} min`;
  }

  function span(cls, text) {
    const node = document.createElement("span");
    node.className = cls;
    node.textContent = text;
    return node;
  }

  function renderToday(episodes, summary) {
    if (summary) {
      const n = summary.count;
      const earlier = n === 0 ? null : `${n} ${n === 1 ? "cry" : "cries"}, ${summary.crying_minutes} min in all, peak intensity ${summary.avg_stress} on average`;
      let text;
      if (today.open) text = `Crying now, ${duration(today.open.seconds)}. ` + (earlier ? `Earlier today: ${earlier}.` : "The first cry today.");
      else text = earlier ? `Today: ${earlier}.` : "No cries yet today.";
      today.summary.textContent = text;
      today.summary.classList.toggle("now", !!today.open);
    }
    if (!episodes) return;
    today.list.replaceChildren(...episodes.map((e) => {
      const li = document.createElement("li");
      li.dataset.id = e.id;
      li.append(span("when", timeOf(e.start)), span("dur", duration(e.duration_s)));
      if (e.confirmed) li.append(span("need confirmed", `${name(e.confirmed)}, you confirmed`));
      else if (e.need) li.append(span("need", `Guess: ${name(e.need)}, ${Math.round(e.need_conf * 100)}% sure`));
      else li.append(span("need", "No clear guess"));
      const peak = span("peak", "peak ");
      const b = document.createElement("b");
      b.textContent = e.peak_stress;
      peak.append(b);
      li.append(peak);
      return li;
    }));
  }

  let lastSummary = null;

  async function loadToday() {
    try {
      const res = await fetch("api/episodes", { headers: typeof AUTH_HEADERS !== "undefined" ? AUTH_HEADERS : {} });
      if (!res.ok) return;
      const body = await res.json();
      lastSummary = body.summary;
      renderToday(body.episodes, body.summary);
    } catch (err) {
      // the list simply stays empty when the server is unreachable
    }
  }

  document.addEventListener("bt:message", (event) => {
    const d = event.detail;
    if (d.episodes) {
      lastSummary = d.summary;
      today.open = null;
      renderToday(d.episodes, d.summary);
    } else if ("crying" in d) {
      today.open = d.episode || null;
      renderToday(null, lastSummary || { count: 0, crying_minutes: 0, avg_stress: 0 });
    }
  });

  document.addEventListener("bt:stopped", () => {
    today.open = null;
    renderToday(null, lastSummary || { count: 0, crying_minutes: 0, avg_stress: 0 });
  });

  loadToday();

  // ---- context moments: last feed, sleep and diaper change as timestamps ----
  // Stored in localStorage; the hour fields are derived from them every minute
  // and the context frame is sent whenever a derived value changes.
  const MOMENTS_KEY = "bt.context";
  const HOUR = 3600000;
  const state = loadMoments();
  let lastSent = "";

  function loadMoments() {
    try {
      return Object.assign({ age_months: null, teething_day: null, fed_at: null, slept_at: null, woke_at: null, diaper_at: null },
        JSON.parse(localStorage.getItem(MOMENTS_KEY) || "{}"));
    } catch (err) {
      return { age_months: null, teething_day: null, fed_at: null, slept_at: null, woke_at: null, diaper_at: null };
    }
  }

  function saveMoments() {
    try { localStorage.setItem(MOMENTS_KEY, JSON.stringify(state)); } catch (err) { /* private mode: keep in memory */ }
  }

  const dayKey = (d = new Date()) => `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;
  const hoursSince = (ts) => (ts ? Math.max(0, Math.round(((Date.now() - ts) / HOUR) * 10) / 10) : null);
  const asleepNow = () => !!state.slept_at && (!state.woke_at || state.slept_at > state.woke_at);

  function setField(id, value) {
    const input = el(id);
    if (!input) return;
    input.value = value === null || value === undefined ? "" : String(value);
  }

  function applyMoments(force) {
    if (state.teething_day && state.teething_day !== dayKey()) { state.teething_day = null; saveMoments(); }
    const asleep = asleepNow();
    setField("age_months", state.age_months);
    setField("hours_since_feed", hoursSince(state.fed_at));
    el("asleep").checked = asleep;
    setField("hours_awake", asleep ? 0 : hoursSince(state.woke_at));
    setField("hours_since_diaper", hoursSince(state.diaper_at));
    el("teething_or_vaccine").checked = state.teething_day === dayKey();
    const stamps = [];
    if (state.fed_at) stamps.push(`Fed ${timeOf(state.fed_at)}`);
    if (asleep) stamps.push(`Asleep since ${timeOf(state.slept_at)}`);
    else if (state.woke_at) stamps.push(`Awake since ${timeOf(state.woke_at)}`);
    if (state.diaper_at) stamps.push(`Diaper ${timeOf(state.diaper_at)}`);
    el("moments-status").textContent = stamps.length ? stamps.join(" · ") : "Tap when it happens; the hours below update by themselves.";
    document.querySelectorAll(".moments button").forEach((b) => {
      b.classList.toggle("done", (b.dataset.moment === "slept" && asleep) || (b.dataset.moment === "woke" && !asleep && !!state.woke_at));
    });
    const frame = typeof readContext === "function" ? JSON.stringify(readContext()) : "";
    if ((force || frame !== lastSent) && typeof sendContext === "function") {
      lastSent = frame;
      sendContext();
    }
  }

  document.querySelectorAll(".moments button").forEach((b) => b.addEventListener("click", () => {
    const now = Date.now();
    const which = b.dataset.moment;
    if (which === "fed") state.fed_at = now;
    if (which === "slept") state.slept_at = now;
    if (which === "woke") state.woke_at = now;
    if (which === "diaper") state.diaper_at = now;
    saveMoments();
    applyMoments(true);
  }));

  // Manual edits remain the fallback: a typed number of hours sets the moment.
  const fromHours = (id) => { const v = el(id).value; return v === "" ? null : Date.now() - Number(v) * HOUR; };
  el("hours_since_feed").addEventListener("change", () => { state.fed_at = fromHours("hours_since_feed"); saveMoments(); applyMoments(true); });
  el("hours_since_diaper").addEventListener("change", () => { state.diaper_at = fromHours("hours_since_diaper"); saveMoments(); applyMoments(true); });
  el("hours_awake").addEventListener("change", () => {
    state.woke_at = fromHours("hours_awake");
    if (state.woke_at !== null && asleepNow()) state.slept_at = state.woke_at - 1;   // awake again
    saveMoments(); applyMoments(true);
  });
  el("asleep").addEventListener("change", () => {
    if (el("asleep").checked) state.slept_at = Date.now();
    else state.woke_at = Date.now();
    saveMoments(); applyMoments(true);
  });
  el("age_months").addEventListener("change", () => {
    const v = el("age_months").value;
    state.age_months = v === "" ? null : Number(v);
    saveMoments(); applyMoments(true);
  });
  el("teething_or_vaccine").addEventListener("change", () => {
    state.teething_day = el("teething_or_vaccine").checked ? dayKey() : null;
    saveMoments(); applyMoments(true);
  });

  applyMoments(false);
  setInterval(() => applyMoments(false), 60000);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") applyMoments(false); });

  // ---- alerts: opt-in notification when crying starts, optional soft sound ---
  // Never on by default. Works without the notification permission: then only
  // the sound (if chosen) plays, and nothing errors.
  const ALERTS_KEY = "bt.alerts";
  const ALERT_COOLDOWN_MS = 30000;
  const alerts = Object.assign({ enabled: false, sound: false }, readJson(ALERTS_KEY));
  let wasCrying = false;
  let lastAlertAt = 0;
  let chimeContext = null;

  function readJson(key) {
    try { return JSON.parse(localStorage.getItem(key) || "{}") || {}; } catch (err) { return {}; }
  }

  function permission() {
    return typeof Notification === "undefined" ? "unsupported" : Notification.permission;
  }

  function alertStatus() {
    if (!alerts.enabled) return "Off. When on, a notification is shown if this page is in the background.";
    const p = permission();
    const sound = alerts.sound ? " A soft sound plays as well." : "";
    if (p === "granted") return "On. You will be notified when this page is in the background." + sound;
    if (p === "denied") return "On, but notifications are blocked in the browser settings." + (alerts.sound ? " The soft sound still plays." : " Turn on the sound to hear it anyway.");
    if (p === "unsupported") return "On. This browser has no notifications;" + (alerts.sound ? " the soft sound plays." : " turn on the sound to hear it.");
    return "On. Waiting for the browser's permission." + sound;
  }

  function renderAlerts() {
    el("alert_enabled").checked = alerts.enabled;
    el("alert_sound").checked = alerts.sound;
    el("alert-status").textContent = alertStatus();
  }

  function saveAlerts() {
    try { localStorage.setItem(ALERTS_KEY, JSON.stringify(alerts)); } catch (err) { /* keep in memory */ }
    renderAlerts();
  }

  function chime() {
    try {
      chimeContext = chimeContext || new (window.AudioContext || window.webkitAudioContext)();
      const ctx = chimeContext;
      const play = () => {
        const t0 = ctx.currentTime;
        [[880, 0], [1175, 0.18]].forEach(([freq, at]) => {       // above the cry pitch range, so the detector ignores it
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.frequency.value = freq;
          gain.gain.setValueAtTime(0.0001, t0 + at);
          gain.gain.exponentialRampToValueAtTime(0.08, t0 + at + 0.02);
          gain.gain.exponentialRampToValueAtTime(0.0001, t0 + at + 0.3);
          osc.connect(gain).connect(ctx.destination);
          osc.start(t0 + at);
          osc.stop(t0 + at + 0.32);
        });
      };
      if (ctx.state === "suspended") ctx.resume().then(play, () => {});
      else play();
    } catch (err) { /* no audio output: stay silent */ }
  }

  function notify() {
    if (permission() !== "granted" || document.visibilityState !== "hidden") return;
    try {
      const n = new Notification("Baby Translator", { body: "Crying started.", tag: "bt-cry", silent: true });
      n.onclick = () => { window.focus(); n.close(); };
    } catch (err) { /* some browsers only allow notifications from a service worker */ }
  }

  function onCryStart() {
    if (!alerts.enabled) return;
    const now = Date.now();
    if (now - lastAlertAt < ALERT_COOLDOWN_MS) return;
    lastAlertAt = now;
    notify();
    if (alerts.sound) chime();
  }

  el("alert_enabled").addEventListener("change", () => {
    alerts.enabled = el("alert_enabled").checked;
    saveAlerts();
    if (alerts.enabled && permission() === "default") {
      try {
        Promise.resolve(Notification.requestPermission()).then(renderAlerts, renderAlerts);
      } catch (err) { renderAlerts(); }
    }
  });
  el("alert_sound").addEventListener("change", () => {
    alerts.sound = el("alert_sound").checked;
    saveAlerts();
    if (alerts.sound) chime();                                   // a preview, inside the tap
  });

  document.addEventListener("bt:message", (event) => {
    const d = event.detail;
    if (!("crying" in d)) return;
    if (d.crying && !wasCrying) onCryStart();
    wasCrying = d.crying;
  });

  renderAlerts();

  // ---- confirmation flow: the question is about the cry that just ended -----
  const PANEL_TTL_MS = 120000;
  const panel = el("feedback");
  let panelTimer = null;

  function hidePanel() {
    clearTimeout(panelTimer);
    panelTimer = null;
    panel.hidden = true;
    undo.hidden = true;                 // declared below; only ever called after this script has run
    el("feedback-episode").textContent = "";
    if (typeof feedbackEpisode !== "undefined") feedbackEpisode = null;
  }

  function askAbout(episode) {
    clearTimeout(panelTimer);
    if (typeof feedbackEpisode !== "undefined") feedbackEpisode = episode.id;
    el("feedback-episode").textContent = `The cry at ${timeOf(episode.start)}, ${duration(episode.duration_s)}.`;
    el("feedback-status").textContent = "";
    panel.hidden = false;
    panelTimer = setTimeout(hidePanel, PANEL_TTL_MS);
  }

  // Undo: one button under the status line, shown once an answer has been saved.
  // DELETE api/feedback/last removes the record and its clip, clears the
  // episode's answer and refits the personal model; the reply carries the
  // learning state and today's list, which are re-rendered here.
  const UNDO_WINDOW_MS = 20000;
  const undo = document.createElement("button");
  undo.type = "button";
  undo.className = "secondary undo";
  undo.textContent = "Undo last answer";
  undo.hidden = true;
  el("feedback-status").insertAdjacentElement("afterend", undo);

  function showLearning(learning) {
    if (learning && typeof learningText === "function") el("learning").textContent = learningText(learning);
  }

  undo.addEventListener("click", async () => {
    undo.disabled = true;
    el("feedback-status").textContent = "Removing…";
    try {
      const res = await fetch("api/feedback/last", { method: "DELETE", headers: typeof AUTH_HEADERS !== "undefined" ? AUTH_HEADERS : {} });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        el("feedback-status").textContent = res.status === 404 ? "Nothing to undo." : "Could not remove it.";
      } else {
        if (typeof feedbackCount !== "undefined") feedbackCount = body.count || 0;
        showLearning(body.learning);
        if (body.episodes) renderToday(body.episodes, body.summary);
        el("feedback-status").textContent = `Removed your answer${body.undone && body.undone.answer ? ` (${name(body.undone.answer)})` : ""}. You can answer again.`;
        undo.hidden = true;
        clearTimeout(panelTimer);
        panelTimer = setTimeout(hidePanel, PANEL_TTL_MS);
      }
    } catch (err) {
      el("feedback-status").textContent = "Could not reach the server.";
    }
    undo.disabled = false;
  });

  document.addEventListener("bt:message", (event) => {
    const d = event.detail;
    if (d.closed) { undo.hidden = true; askAbout(d.closed); }
    if (d.feedback === "saved") {
      if (d.episodes) renderToday(d.episodes, d.summary);
      undo.hidden = false;
      clearTimeout(panelTimer);
      panelTimer = setTimeout(hidePanel, UNDO_WINDOW_MS);     // time to read "Saved" and to undo a wrong tap
    }
  });
})();

// With an access token (app.js AUTH_HEADERS) the CSV link cannot send the header itself:
// fetch the file with it and save the result under the server's file name.
(() => {
  const link = document.getElementById("export");
  if (!link || typeof AUTH_HEADERS === "undefined" || !AUTH_HEADERS.Authorization) return;
  link.addEventListener("click", async (event) => {
    event.preventDefault();
    const res = await fetch(link.getAttribute("href"), { headers: AUTH_HEADERS });
    if (!res.ok) return;
    const name = (/filename="([^"]+)"/.exec(res.headers.get("content-disposition") || "") || [])[1] || "episodes.csv";
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    a.click();
    URL.revokeObjectURL(url);
  });
})();
