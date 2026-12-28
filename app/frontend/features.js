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
      const parts = [];
      if (today.open) parts.push(`Crying now, ${duration(today.open.seconds)}`);
      parts.push(n === 0 ? "No cries yet today" : `${n} ${n === 1 ? "cry" : "cries"}, ${summary.crying_minutes} min crying, average stress ${summary.avg_stress}`);
      today.summary.textContent = parts.join(" · ") + ".";
      today.summary.classList.toggle("now", !!today.open);
    }
    if (!episodes) return;
    today.list.replaceChildren(...episodes.map((e) => {
      const li = document.createElement("li");
      li.dataset.id = e.id;
      li.append(span("when", timeOf(e.start)), span("dur", duration(e.duration_s)));
      if (e.confirmed) li.append(span("need confirmed", `${name(e.confirmed)} (you confirmed)`));
      else if (e.need) li.append(span("need", `${name(e.need)}? ${Math.round(e.need_conf * 100)}%`));
      else li.append(span("need", "Need unclear"));
      const peak = span("peak", "stress peak ");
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
      const res = await fetch("api/episodes");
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
})();
