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
})();
