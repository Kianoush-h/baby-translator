// Today charts: the day strip, cries by hour, the reasons donut, intensity over the day and
// the week card, drawn with Chart.js (vendor/chart.umd.js) from GET api/today and api/week.
// Every chart has a caption in words (the screen-reader text and the no-canvas fallback), a
// tooltip, and a tap that opens the episode sheet through window.nav. Colour is never the only
// cue: reasons carry a canvas pattern and a point shape, moods a shape. The theme is read from
// the CSS tokens and read again when the colour scheme changes; under prefers-reduced-motion
// Chart.js draws without animation. Without Chart.js (blocked or missing) the captions and the
// empty states still render and the page keeps working.
(() => {
  const el = (id) => document.getElementById(id);
  const REASONS = ["hungry", "tired", "discomfort", "pain", "burping", "lonely"];
  const MOODS = ["calm", "fussy", "distressed"];
  const REASON_COLOUR = {
    light: { hungry: "#0E7490", tired: "#6D28D9", discomfort: "#B45309", pain: "#BE123C", burping: "#475569", lonely: "#166534" },
    dark: { hungry: "#22B8D6", tired: "#C4B5FD", discomfort: "#FBBF24", pain: "#FB7185", burping: "#CBD5E1", lonely: "#4ADE80" },
  };
  const REASON_PATTERN = { hungry: "solid", tired: "stripes", discomfort: "dots", pain: "crosshatch", burping: "horizontal", lonely: "vertical" };
  const REASON_POINT = { hungry: "circle", tired: "triangle", discomfort: "rect", pain: "rectRot", burping: "cross", lonely: "star" };
  const MOOD_POINT = { calm: "circle", fussy: "rect", distressed: "rectRot" };
  const MOOD_SHAPE = { calm: "\u25CF", fussy: "\u25A0", distressed: "\u25C6" };   // ● ■ ◆
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const HEIGHTS = { "chart-strip": 56, "chart-day": 180, "chart-reasons": 220, "chart-intensity": 180, "chart-week": 180 };
  const REFRESH_MS = 60000;
  const ChartJS = window.Chart || null;

  const headers = () => (typeof AUTH_HEADERS !== "undefined" ? AUTH_HEADERS : {});
  const name = (key) => (key === "unknown" ? "Not sure" : typeof label === "function" ? label(key) : key || "\u2014");
  const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "");
  const reduced = () => !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const hhmm = (iso) => (iso && iso.length >= 16 ? iso.slice(11, 16) : "");       // the wall clock as the server stamped it
  const pad2 = (n) => String(n).padStart(2, "0");
  const hourLabel = (h) => `${pad2(h)}:00`;
  const dayMonth = (iso) => { const [, m, d] = (iso || "").slice(0, 10).split("-"); return m && d ? `${Number(d)} ${MONTHS[Number(m) - 1]}` : ""; };
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  function duration(seconds) {
    const s = Math.round(Number(seconds) || 0);
    if (s < 60) return `${s} s`;
    const m = Math.floor(s / 60);
    return s % 60 ? `${m} min ${s % 60} s` : `${m} min`;
  }
  function minutes(m) {
    const v = Number(m) || 0;
    return v >= 10 ? String(Math.round(v)) : String(Math.round(v * 10) / 10);
  }
  function hourOf(iso) {
    if (!iso || iso.length < 16) return null;
    const h = Number(iso.slice(11, 13)), mi = Number(iso.slice(14, 16)), s = Number(iso.slice(17, 19)) || 0;
    return isFinite(h) && isFinite(mi) ? h + mi / 60 + s / 3600 : null;
  }

  // ---- theme: the CSS tokens, read once and again on a scheme change ----------------------------
  let T = readTheme();
  function readTheme() {
    const css = getComputedStyle(document.documentElement);
    const v = (n, fallback) => (css.getPropertyValue(n) || "").trim() || fallback;
    const dark = !!(window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches);
    const reason = {};
    for (const r of REASONS) reason[r] = v(`--reason-${r}`, REASON_COLOUR[dark ? "dark" : "light"][r]);
    return {
      dark,
      fg: v("--fg", dark ? "#E3F4F8" : "#164E63"),
      fg2: v("--fg-2", dark ? "#A7C9D4" : "#3B6E80"),
      line: v("--line", dark ? "#1A3D49" : "#CDEFF6"),
      border: v("--border", dark ? "#1F4A58" : "#A5F3FC"),
      card: v("--card", dark ? "#122A33" : "#FFFFFF"),
      muted: v("--muted", v("--tile", dark ? "#183641" : "#E8F1F6")),
      primary: v("--primary", dark ? "#22B8D6" : "#0891B2"),
      primaryText: v("--primary-text", dark ? "#5CD3EA" : "#0E7490"),
      mood: {
        calm: v("--calm", v("--accent", dark ? "#34D399" : "#059669")),
        fussy: v("--fussy", v("--amber", dark ? "#FBBF24" : "#B45309")),
        distressed: v("--distressed", v("--red", dark ? "#F87171" : "#DC2626")),
      },
      reason,
      font: ((document.body && getComputedStyle(document.body).fontFamily) || "").trim() || "'Atkinson Hyperlegible', system-ui, sans-serif",
    };
  }

  // ---- patterns: 8 px tiles, one per reason, solid for confirmed and lighter hatched for guessed --
  const patterns = new Map();
  function alpha(hex, a) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex.trim());
    if (!m) return hex;
    return `rgba(${parseInt(m[1], 16)}, ${parseInt(m[2], 16)}, ${parseInt(m[3], 16)}, ${a})`;
  }
  function pattern(reason, kind = "confirmed") {
    const key = `${reason}:${kind}:${T.dark ? "d" : "l"}`;
    if (patterns.has(key)) return patterns.get(key);
    const colour = T.reason[reason] || T.primary;
    const style = REASON_PATTERN[reason] || "solid";
    const guessed = kind === "guessed";
    let made = colour;
    if (!(style === "solid" && !guessed)) {
      const size = 8;
      const tile = document.createElement("canvas");
      tile.width = tile.height = size;
      const c = tile.getContext("2d");
      if (c) {
        c.fillStyle = guessed ? alpha(colour, 0.45) : colour;
        if (style !== "solid" || guessed) c.fillRect(0, 0, size, size);
        if (style !== "solid") {
          c.strokeStyle = guessed ? colour : T.card;
          c.fillStyle = guessed ? colour : T.card;
          c.lineWidth = 1.5;
          c.lineCap = "square";
          if (style === "stripes" || style === "crosshatch") {
            c.beginPath(); c.moveTo(-1, size + 1); c.lineTo(size + 1, -1); c.moveTo(-1, 1); c.lineTo(1, -1); c.moveTo(size - 1, size + 1); c.lineTo(size + 1, size - 1); c.stroke();
          }
          if (style === "crosshatch") {
            c.beginPath(); c.moveTo(-1, -1); c.lineTo(size + 1, size + 1); c.stroke();
          }
          if (style === "dots") {
            c.beginPath(); c.arc(2, 2, 1.3, 0, Math.PI * 2); c.arc(6, 6, 1.3, 0, Math.PI * 2); c.fill();
          }
          if (style === "horizontal") {
            c.beginPath(); c.moveTo(0, 2); c.lineTo(size, 2); c.moveTo(0, 6); c.lineTo(size, 6); c.stroke();
          }
          if (style === "vertical") {
            c.beginPath(); c.moveTo(2, 0); c.lineTo(2, size); c.moveTo(6, 0); c.lineTo(6, size); c.stroke();
          }
        } else if (guessed) {                         // solid reason, guessed: lighter fill with a thin diagonal
          c.strokeStyle = colour; c.lineWidth = 1;
          c.beginPath(); c.moveTo(-1, size + 1); c.lineTo(size + 1, -1); c.stroke();
        }
        const ctx = document.createElement("canvas").getContext("2d");
        made = (ctx && ctx.createPattern(tile, "repeat")) || colour;
      }
    }
    patterns.set(key, made);
    return made;
  }

  // ---- containers: canvas, empty-state text, caption and (donut) legend inside each id -----------
  const mounts = {};
  function mount(id) {
    const host = el(id);
    if (!host) return null;
    if (mounts[id]) return mounts[id];
    // The skeleton's container is the chart box itself (class chart-box, fixed height); the caption
    // and the legend go after it. A bare container gets a box of its own.
    let box = host;
    if (!host.classList.contains("chart-box")) {
      box = document.createElement("div");
      box.className = "chart-box";
      box.style.height = `${HEIGHTS[id] || 180}px`;
      host.append(box);
    }
    const canvas = document.createElement("canvas");
    canvas.setAttribute("role", "img");
    const empty = document.createElement("p");
    empty.className = "chart-empty";
    empty.setAttribute("aria-hidden", "true");
    empty.hidden = true;
    box.append(canvas, empty);
    const caption = document.createElement("p");
    caption.className = "hint chart-caption";
    caption.id = `${id}-caption`;
    canvas.setAttribute("aria-labelledby", caption.id);
    box.insertAdjacentElement("afterend", caption);
    let legend = null;
    if (id === "chart-reasons") {
      legend = document.createElement("ul");
      legend.className = "chart-legend";
      legend.setAttribute("aria-label", "Reasons, confirmed and guessed");
      caption.insertAdjacentElement("afterend", legend);
    }
    const m = { id, host, box, canvas, empty, caption, legend, chart: null };
    mounts[id] = m;
    return m;
  }
  function setCaption(m, text) {
    m.caption.textContent = text;
    m.canvas.setAttribute("aria-label", text);
  }
  function setEmpty(m, text) {
    m.empty.textContent = text || "";
    m.empty.hidden = !text;
    m.box.classList.toggle("is-empty", !!text);
  }

  // ---- Chart.js defaults and the shared option pieces ------------------------------------------
  function applyDefaults() {
    if (!ChartJS) return;
    const d = ChartJS.defaults;
    d.font.family = T.font;
    d.font.size = 16;
    d.color = T.fg2;
    d.borderColor = T.line;
    d.responsive = true;
    d.maintainAspectRatio = false;
  }
  const animation = (first) => (reduced() ? false : { duration: first ? 400 : 250, easing: "easeOutQuart" });
  const EVENTS = ["mousemove", "mouseout", "click", "touchstart", "touchmove"];
  function tooltip(callbacks, extra = {}) {
    return Object.assign({
      enabled: true, backgroundColor: T.card, titleColor: T.fg, bodyColor: T.fg, borderColor: T.border,
      borderWidth: 1, cornerRadius: 12, padding: 10, displayColors: false, caretSize: 6,
      titleFont: { size: 16, weight: "700", family: T.font }, bodyFont: { size: 16, family: T.font },
      callbacks,
    }, extra);
  }
  const scaleColours = () => ({ ticks: { color: T.fg2, font: { size: 16 } }, grid: { color: T.line }, border: { color: T.border } });
  function base(first) {
    return { animation: animation(first), responsive: true, maintainAspectRatio: false, events: EVENTS, plugins: { legend: { display: false } } };
  }
  function draw(m, config) {
    if (!ChartJS) return;
    if (m.chart) {
      m.chart.data = config.data;
      m.chart.options = config.options;
      m.chart.update();
      return;
    }
    m.chart = new ChartJS(m.canvas, config);
  }

  // Plugins: the centre text of the donut and the "now" tick on the strip.
  const centrePlugin = {
    id: "btCentre",
    afterDraw(chart) {
      const t = chart.$centre;
      if (!t) return;
      const { ctx, chartArea } = chart;
      const x = (chartArea.left + chartArea.right) / 2, y = (chartArea.top + chartArea.bottom) / 2;
      ctx.save();
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = T.fg;
      if (t.big !== undefined) {
        ctx.font = `700 32px ${T.font}`;
        ctx.fillText(String(t.big), x, y - 10);
        ctx.font = `16px ${T.font}`;
        ctx.fillStyle = T.fg2;
        ctx.fillText(t.small, x, y + 16);
      } else {
        ctx.font = `700 16px ${T.font}`;
        ctx.fillText(t.small, x, y);
      }
      ctx.restore();
    },
  };
  // The strip's track (the day so far, on the card) and the part still to come (tile colour) are drawn
  // here rather than as datasets, so every tap on the strip hits the nearest cry and nothing else.
  const nowPlugin = {
    id: "btNow",
    beforeDatasetsDraw(chart) {
      const h = chart.$now;
      if (h === undefined || h === null || !chart.scales.x) return;
      const { ctx, chartArea } = chart;
      const x0 = chart.scales.x.getPixelForValue(0), x1 = chart.scales.x.getPixelForValue(24);
      const xn = chart.scales.x.getPixelForValue(Math.min(24, h));
      ctx.save();
      ctx.fillStyle = T.muted;
      ctx.fillRect(xn, chartArea.top, x1 - xn, chartArea.bottom - chartArea.top);
      ctx.strokeStyle = T.line;
      ctx.lineWidth = 1;
      ctx.strokeRect(x0 + 0.5, chartArea.top + 0.5, x1 - x0 - 1, chartArea.bottom - chartArea.top - 1);
      ctx.restore();
    },
    afterDatasetsDraw(chart) {
      const h = chart.$now;
      if (h === undefined || h === null || !chart.scales.x) return;
      const { ctx, chartArea } = chart;
      const x = chart.scales.x.getPixelForValue(h);
      ctx.save();
      ctx.strokeStyle = T.fg;
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x, chartArea.top); ctx.lineTo(x, chartArea.bottom); ctx.stroke();
      ctx.restore();
    },
  };

  // ---- data ---------------------------------------------------------------------------------------
  let today = null;      // body of api/today
  let week = null;       // body of api/week
  let firstDraw = true;
  const nowHour = () => (today && hourOf(today.now)) ?? (new Date().getHours() + new Date().getMinutes() / 60);
  const episodesAsc = () => (today ? today.episodes.slice().sort((a, b) => a.start_h - b.start_h) : []);
  const moodOf = (e) => (MOOD_POINT[e.mood] ? e.mood : "fussy");
  const moodColour = (mood) => T.mood[mood] || T.mood.fussy;

  // ---- 1. day strip ------------------------------------------------------------------------------
  function renderStrip() {
    const m = mount("chart-strip");
    if (!m) return;
    const eps = episodesAsc();
    const now = nowHour();
    if (!eps.length) {
      setCaption(m, "The day's cries will appear here as blocks.");
      setEmpty(m, "The day's cries will appear here as blocks.");
    } else {
      setEmpty(m, "");
      const first = eps[0], last = eps[eps.length - 1];
      setCaption(m, `${plural(eps.length, "cry", "cries")} today, ${eps.length === 1 ? `at ${hhmm(first.start)}` : `the first at ${hhmm(first.start)} and the last at ${hhmm(last.start)}`}. The grey part of the strip is still to come.`);
    }
    if (!ChartJS) return;
    const bars = eps.map((e) => ({ x: [e.start_h, Math.max(e.end_h, e.start_h)], y: 0 }));
    const config = {
      type: "bar",
      plugins: [nowPlugin],
      data: {
        datasets: [
          { label: "cries", data: bars, backgroundColor: eps.map((e) => moodColour(moodOf(e))), borderWidth: 0, minBarLength: 6,
            barPercentage: 1, categoryPercentage: 1, grouped: false, borderRadius: 2, order: 1 },
        ],
      },
      options: Object.assign(base(firstDraw), {
        indexAxis: "y",
        // A short cry is a 6 px block: the tap lands on the nearest block along the strip, not only on it.
        interaction: { mode: "nearest", axis: "x", intersect: false },
        scales: {
          x: Object.assign({ type: "linear", min: 0, max: 24, ticks: { stepSize: 6, callback: (v) => hourLabel(v), color: T.fg2, font: { size: 16 } },
            grid: { color: T.line }, border: { color: T.border } }),
          y: { type: "linear", min: -0.5, max: 0.5, display: false },
        },
        plugins: {
          legend: { display: false },
          tooltip: tooltip({
            title: () => "",
            label: (c) => { const e = eps[c.dataIndex]; return e ? `${hhmm(e.start)}, ${duration(e.duration_s)}, ${moodOf(e)}, peak ${e.peak_stress}` : ""; },
          }),
        },
        onClick: (evt, elements, chart) => {
          const hit = elements[0] || chart.getElementsAtEventForMode(evt, "nearest", { axis: "x", intersect: false }, true)[0];
          if (hit && eps[hit.index]) openEpisode(eps[hit.index]);
        },
        onHover: (evt, elements) => { if (evt.native && evt.native.target) evt.native.target.style.cursor = elements.length ? "pointer" : ""; },
      }),
    };
    draw(m, config);
    m.chart.$now = now;
    if (reduced() || firstDraw) m.chart.draw();
  }

  // ---- 2. cries by hour ----------------------------------------------------------------------------
  function renderHours() {
    const m = mount("chart-day");
    if (!m) return;
    const hours = today ? today.hours : [];
    const total = hours.reduce((s, h) => s + h.count, 0);
    const nowH = Math.min(23, Math.floor(nowHour()));
    // The bars count cries, so a few short cries make a whole bar and not a sliver of a minute; the
    // minutes stay in the tooltip and in the caption's busiest hour.
    if (!total) {
      setCaption(m, "Nothing yet. Each bar counts the cries in one hour.");
      setEmpty(m, "Nothing yet. Each bar counts the cries in one hour.");
    } else {
      setEmpty(m, "");
      const top = hours.reduce((a, b) => (b.count > a.count || (b.count === a.count && b.minutes > a.minutes) ? b : a), hours[0]);
      const mins = hours.reduce((s, h) => s + Number(h.minutes || 0), 0);
      setCaption(m, `${plural(total, "cry", "cries")} today, ${minutes(mins)} min in all; most between ${hourLabel(top.hour)} and ${hourLabel((top.hour + 1) % 24)}: ${plural(top.count, "cry", "cries")}, ${minutes(top.minutes)} min. Each bar counts the cries in one hour; the minutes are in the tooltip.`);
    }
    if (!ChartJS) return;
    const labels = Array.from({ length: 24 }, (_, h) => hourLabel(h));
    const config = {
      type: "bar",
      data: {
        labels,
        datasets: [{
          label: "cries", data: hours.map((h) => h.count),
          backgroundColor: hours.map((h) => (h.mood ? moodColour(h.mood) : T.primary)),
          borderColor: T.primary, borderWidth: hours.map((h) => (h.hour === nowH ? 2 : 0)), borderSkipped: false, borderRadius: 3,
        }],
      },
      options: Object.assign(base(firstDraw), {
        interaction: { mode: "index", intersect: false },
        scales: {
          x: Object.assign(scaleColours(), { grid: { display: false }, ticks: { color: T.fg2, font: { size: 16 }, autoSkip: false, maxRotation: 0, callback: (v, i) => (i % 6 === 0 ? labels[i] : "") } }),
          y: Object.assign(scaleColours(), { beginAtZero: true, suggestedMax: 2, title: { display: true, text: "cries", color: T.fg2, font: { size: 16 } }, ticks: { color: T.fg2, font: { size: 16 }, maxTicksLimit: 4, precision: 0, stepSize: 1 } }),
        },
        plugins: {
          legend: { display: false },
          tooltip: tooltip({
            title: (items) => (items.length ? `${hourLabel(items[0].dataIndex)} to ${hourLabel((items[0].dataIndex + 1) % 24)}` : ""),
            label: (c) => { const h = hours[c.dataIndex]; return h ? `${plural(h.count, "cry", "cries")}, ${minutes(h.minutes)} min${h.mood ? `, ${h.mood}` : ""}` : ""; },
          }),
        },
        onClick: (evt, elements, chart) => {
          const hit = elements[0] || chart.getElementsAtEventForMode(evt, "index", { intersect: false }, true)[0];
          if (!hit) return;
          const h = hit.index;
          const list = episodesAsc().filter((e) => Math.floor(e.start_h) === h);
          if (list.length) openList(`${hourLabel(h)} to ${hourLabel((h + 1) % 24)}`, list);
        },
        onHover: (evt, elements) => { if (evt.native && evt.native.target) evt.native.target.style.cursor = elements.length && hours[elements[0].index] && hours[elements[0].index].count ? "pointer" : ""; },
      }),
    };
    draw(m, config);
  }

  // ---- 3. reasons donut ------------------------------------------------------------------------------
  function renderReasons() {
    const m = mount("chart-reasons");
    if (!m) return;
    const r = today ? today.reasons : { confirmed: {}, guessed: {} };
    const confirmed = REASONS.map((k) => r.confirmed[k] || 0);
    const guessed = REASONS.map((k) => r.guessed[k] || 0);
    const nConfirmed = Object.values(r.confirmed || {}).reduce((s, v) => s + (v || 0), 0);
    const nGuessed = guessed.reduce((s, v) => s + v, 0);
    const unknown = r.confirmed.unknown || 0;
    const anything = nConfirmed + nGuessed > 0;
    if (!anything) {
      setCaption(m, "No answers yet. Answer the question after a cry and this fills in.");
      setEmpty(m, "");
    } else {
      setEmpty(m, "");
      const parts = REASONS.filter((k, i) => confirmed[i]).map((k) => `${name(k)} ${confirmed[REASONS.indexOf(k)]}`);
      const conf = nConfirmed ? `${plural(nConfirmed, "confirmed answer", "confirmed answers")}${parts.length ? `: ${parts.join(", ")}` : ""}${unknown ? ` (${unknown} not sure)` : ""}.` : "No confirmed answers yet.";
      const guess = nGuessed ? ` ${plural(nGuessed, "cry", "cries")} without an answer, counted by the guess and drawn hatched and lighter.` : "";
      setCaption(m, `${conf}${guess}`);
    }
    renderLegend(m, confirmed, guessed);
    if (!ChartJS) return;
    const labels = REASONS.map((k) => name(k)).concat(REASONS.map((k) => `${name(k)}, guessed`));
    const values = anything ? confirmed.concat(guessed) : [1];
    const colours = anything ? REASONS.map((k) => pattern(k, "confirmed")).concat(REASONS.map((k) => pattern(k, "guessed"))) : [T.muted];
    const config = {
      type: "doughnut",
      plugins: [centrePlugin],
      data: { labels: anything ? labels : ["No answers yet"], datasets: [{ data: values, backgroundColor: colours, borderColor: T.card, borderWidth: 2, hoverOffset: anything ? 6 : 0 }] },
      options: Object.assign(base(firstDraw), {
        cutout: "68%",
        interaction: { mode: "point", intersect: true },
        plugins: {
          legend: { display: false },
          tooltip: tooltip({
            title: () => "",
            label: (c) => {
              if (!anything) return "No answers yet";
              const i = c.dataIndex % 6;
              return `${name(REASONS[i])}, ${confirmed[i]} confirmed, ${guessed[i]} guessed`;
            },
          }, { enabled: anything }),
        },
        onClick: (evt, elements) => {
          if (!anything || !elements.length) return;
          const i = elements[0].index % 6, reason = REASONS[i];
          const list = episodesAsc().filter((e) => e.confirmed === reason || (!e.confirmed && e.need === reason));
          openList(name(reason), list, reason);
        },
        onHover: (evt, elements) => { if (evt.native && evt.native.target) evt.native.target.style.cursor = anything && elements.length ? "pointer" : ""; },
      }),
    };
    draw(m, config);
    m.chart.$centre = anything ? { big: nConfirmed, small: "confirmed" } : { small: "No answers yet" };
    if (reduced() || firstDraw) m.chart.draw();
  }

  function renderLegend(m, confirmed, guessed) {
    if (!m.legend) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    m.legend.replaceChildren(...REASONS.map((k, i) => {
      const li = document.createElement("li");
      const sw = document.createElement("canvas");
      sw.className = "swatch";
      sw.width = sw.height = Math.round(20 * dpr);
      sw.setAttribute("aria-hidden", "true");
      const c = sw.getContext("2d");
      if (c) {
        c.scale(dpr, dpr);
        c.fillStyle = pattern(k, "confirmed"); c.fillRect(0, 0, 10, 20);
        c.fillStyle = pattern(k, "guessed"); c.fillRect(10, 0, 10, 20);
        c.strokeStyle = T.border; c.lineWidth = 1; c.strokeRect(0.5, 0.5, 19, 19);
      }
      const label = document.createElement("span"); label.className = "name"; label.textContent = name(k);
      const n = document.createElement("span"); n.className = "n";
      n.textContent = !confirmed[i] && !guessed[i] ? "none yet" : `${confirmed[i]} confirmed${guessed[i] ? `, ${guessed[i]} guessed` : ""}`;
      li.append(sw, label, n);
      li.dataset.reason = k;
      if (!confirmed[i] && !guessed[i]) li.classList.add("zero");
      return li;
    }));
  }

  // ---- 4. intensity over the day ---------------------------------------------------------------------
  function renderIntensity() {
    const m = mount("chart-intensity");
    if (!m) return;
    const eps = episodesAsc();
    if (!eps.length) {
      setCaption(m, "Each cry becomes a point. Intensity is how the cry sounds, not pain.");
      setEmpty(m, "Each cry becomes a point.");
    } else {
      setEmpty(m, "");
      const top = eps.reduce((a, b) => (b.peak_stress > a.peak_stress ? b : a), eps[0]);
      setCaption(m, `Peak intensity ${top.peak_stress} at ${hhmm(top.start)} (${moodOf(top)}); ${eps.filter((e) => e.peak_stress >= 50).length} of ${eps.length} above 50. Intensity is how the cry sounds, not pain.`);
    }
    if (!ChartJS) return;
    const points = eps.map((e) => ({ x: e.start_h, y: e.peak_stress }));
    const config = {
      type: "line",
      data: {
        datasets: [
          { label: "peak", data: points, parsing: false, showLine: eps.length > 1, borderColor: T.fg, borderWidth: 2, borderDash: [6, 4], tension: 0,
            pointStyle: eps.map((e) => MOOD_POINT[moodOf(e)]), pointRadius: eps.length ? 6 : 0, pointHoverRadius: 8, pointHitRadius: 14,
            pointBackgroundColor: eps.map((e) => moodColour(moodOf(e))), pointBorderColor: T.card, pointBorderWidth: 1.5, order: 1 },
          { label: "guide", data: [{ x: 0, y: 50 }, { x: 24, y: 50 }], parsing: false, borderColor: T.border, borderWidth: 1, borderDash: [3, 3], pointRadius: 0, pointHitRadius: 0, order: 2 },
          ...(eps.length ? [] : [{ label: "flat", data: [{ x: 0, y: 0 }, { x: 24, y: 0 }], parsing: false, borderColor: T.fg2, borderWidth: 2, pointRadius: 0, pointHitRadius: 0, order: 3 }]),
        ],
      },
      options: Object.assign(base(firstDraw), {
        interaction: { mode: "nearest", intersect: false },
        scales: {
          x: Object.assign(scaleColours(), { type: "linear", min: 0, max: 24, ticks: { stepSize: 6, callback: (v) => hourLabel(v), color: T.fg2, font: { size: 16 } } }),
          y: Object.assign(scaleColours(), { min: 0, max: 100, ticks: { stepSize: 50, color: T.fg2, font: { size: 16 } } }),
        },
        plugins: {
          legend: { display: false },
          tooltip: tooltip({
            title: () => "",
            label: (c) => { const e = eps[c.dataIndex]; return e ? `${hhmm(e.start)}, peak ${e.peak_stress}, ${moodOf(e)}` : ""; },
          }, { filter: (c) => c.datasetIndex === 0 }),
        },
        onClick: (evt, elements) => {
          const hit = elements.find((x) => x.datasetIndex === 0);
          if (hit && eps[hit.index]) openEpisode(eps[hit.index]);
        },
        onHover: (evt, elements) => { if (evt.native && evt.native.target) evt.native.target.style.cursor = elements.some((x) => x.datasetIndex === 0) ? "pointer" : ""; },
      }),
    };
    draw(m, config);
  }

  // ---- 5. this week -----------------------------------------------------------------------------------
  let weekPick = null;    // the day whose numbers the caption shows after a tap
  function sinceText() {
    const started = (week && week.started) || (today && today.started) || "";
    const todayDay = (today && today.day) || (week && week.days.length ? week.days[week.days.length - 1].day : "");
    if (!started) return "";
    return started.slice(0, 10) === todayDay ? `Since the server started at ${hhmm(started)} today.` : `Since the server started on ${dayMonth(started)}.`;
  }
  function weekCaption(m) {
    const days = week ? week.days : [];
    const total = days.reduce((s, d) => s + d.count, 0);
    if (weekPick) {
      const d = weekPick;
      setCaption(m, `${d.weekday} ${dayMonth(d.day)}: ${d.before_start ? "before the server started, not watched." : `${plural(d.count, "cry", "cries")}, ${minutes(d.minutes)} min, average intensity ${d.avg_stress}.`} ${sinceText()}`);
      return;
    }
    if (!total) {
      setCaption(m, `${sinceText() || "History is this server process only."} Days fill in as they pass.`);
      return;
    }
    const mins = days.reduce((s, d) => s + Number(d.minutes || 0), 0);
    const last = days[days.length - 1];
    setCaption(m, `This week ${plural(total, "cry", "cries")}, ${minutes(mins)} min; today ${last ? last.count : 0}. Tap a day for its numbers. ${sinceText()}`);
  }
  function renderWeek() {
    const m = mount("chart-week");
    if (!m) return;
    const days = week ? week.days : [];
    const total = days.reduce((s, d) => s + d.count, 0);
    weekCaption(m);
    setEmpty(m, total ? "" : "Days fill in as they pass.");
    if (!ChartJS) return;
    const todayIndex = days.length - 1;
    const config = {
      type: "bar",
      data: {
        labels: days.map((d) => d.weekday),
        datasets: [
          { type: "bar", label: "cries", data: days.map((d) => d.count), yAxisID: "y", order: 2,
            backgroundColor: days.map((d) => (d.before_start ? T.muted : T.primary)),
            borderColor: T.fg, borderWidth: days.map((_, i) => (i === todayIndex ? 2 : 0)), borderSkipped: false, borderRadius: 3, minBarLength: 0 },
          { type: "line", label: "minutes", data: days.map((d) => d.minutes), yAxisID: "minutes", order: 1,
            borderColor: T.fg2, borderWidth: 2, borderDash: [4, 3], pointRadius: 3, pointBackgroundColor: T.fg2, tension: 0 },
        ],
      },
      options: Object.assign(base(firstDraw), {
        interaction: { mode: "index", intersect: false },
        scales: {
          x: Object.assign(scaleColours(), { grid: { display: false }, ticks: { color: T.fg2, font: { size: 16 }, autoSkip: false, maxRotation: 0 } }),
          y: Object.assign(scaleColours(), { beginAtZero: true, suggestedMax: 1, ticks: { precision: 0, color: T.fg2, font: { size: 16 }, maxTicksLimit: 4 }, title: { display: true, text: "cries", color: T.fg2, font: { size: 16 } } }),
          minutes: Object.assign(scaleColours(), { position: "right", beginAtZero: true, suggestedMax: 1, grid: { drawOnChartArea: false }, ticks: { color: T.fg2, font: { size: 16 }, maxTicksLimit: 4 }, title: { display: true, text: "min", color: T.fg2, font: { size: 16 } } }),
        },
        plugins: {
          legend: { display: false },
          tooltip: tooltip({
            title: (items) => { const d = days[items.length ? items[0].dataIndex : -1]; return d ? `${d.weekday} ${dayMonth(d.day)}` : ""; },
            label: (c) => { const d = days[c.dataIndex]; if (!d) return ""; if (d.before_start) return c.datasetIndex ? "" : "before the server started"; return c.datasetIndex === 0 ? `${plural(d.count, "cry", "cries")}, average intensity ${d.avg_stress}` : `${minutes(d.minutes)} min`; },
          }),
        },
        onClick: (evt, elements, chart) => {
          const hit = elements[0] || chart.getElementsAtEventForMode(evt, "index", { intersect: false }, true)[0];
          if (!hit) return;
          weekPick = days[hit.index] || null;
          weekCaption(m);
        },
        onHover: (evt, elements) => { if (evt.native && evt.native.target) evt.native.target.style.cursor = elements.length ? "pointer" : ""; },
      }),
    };
    draw(m, config);
  }

  // ---- the episode sheet ----------------------------------------------------------------------------
  let shown = null;      // {episode, back} while the sheet shows one cry
  function contextText(ctx) {
    if (!ctx) return "";
    const parts = [];
    if (ctx.hours_since_feed !== null && ctx.hours_since_feed !== undefined) parts.push(`fed ${hoursText(ctx.hours_since_feed)} before`);
    if (ctx.hours_awake !== null && ctx.hours_awake !== undefined) parts.push(ctx.hours_awake === 0 ? "asleep" : `awake ${hoursText(ctx.hours_awake)}`);
    if (ctx.hours_since_diaper !== null && ctx.hours_since_diaper !== undefined) parts.push(`diaper ${hoursText(ctx.hours_since_diaper)} before`);
    if (ctx.teething_or_vaccine) parts.push("teething or vaccination day");
    if (ctx.age_months !== null && ctx.age_months !== undefined) parts.push(`${ctx.age_months} months old`);
    return parts.join(", ");
  }
  const hoursText = (h) => (Number(h) < 1 ? `${Math.round(Number(h) * 60)} min` : `${Math.round(Number(h) * 10) / 10} h`);
  function node(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function socketOpen() {
    return !!(window.btFeed && typeof window.btFeed.open === "function" && window.btFeed.open());
  }
  function openSheet(title, back) {
    if (window.nav && typeof window.nav.openSheet === "function") {
      window.nav.openSheet("sheet-episode", { title, back });
      return true;
    }
    const sheet = el("sheet-episode");
    if (!sheet) return false;
    sheet.hidden = false;
    const t = el("sheet-title");
    if (t) t.textContent = title;
    return true;
  }
  function ring(peak, mean) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 56 56");
    svg.setAttribute("class", "ep-ring");
    svg.setAttribute("aria-hidden", "true");
    const track = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    track.setAttribute("cx", "28"); track.setAttribute("cy", "28"); track.setAttribute("r", "24"); track.setAttribute("class", "track");
    const arc = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    arc.setAttribute("cx", "28"); arc.setAttribute("cy", "28"); arc.setAttribute("r", "24"); arc.setAttribute("class", "arc");
    arc.setAttribute("pathLength", "100"); arc.setAttribute("stroke-dasharray", "100"); arc.setAttribute("stroke-dashoffset", String(100 - Math.max(0, Math.min(100, peak))));
    const meanArc = arc.cloneNode();
    meanArc.setAttribute("class", "arc mean"); meanArc.setAttribute("stroke-dashoffset", String(100 - Math.max(0, Math.min(100, mean))));
    svg.append(track, arc, meanArc);
    return svg;
  }
  function renderEpisode(e, back) {
    const body = el("episode-detail");
    if (!body) return;
    body.replaceChildren();
    body.dataset.episode = e.id;
    if (back && !(window.nav && typeof window.nav.openSheet === "function")) {   // nav.js shows the sheet's own back arrow
      const b = node("button", "link ep-back", "\u2039 Back to the list");
      b.type = "button";
      b.addEventListener("click", back);
      body.append(b);
    }
    const head = node("div", "ep-head");
    const when = node("p", "ep-when");
    when.append(node("b", "", hhmm(e.start)), document.createTextNode(`, ${duration(e.duration_s)}`));
    const mood = node("p", "ep-mood");
    mood.dataset.mood = moodOf(e);
    mood.append(node("span", "shape", MOOD_SHAPE[moodOf(e)]), document.createTextNode(` ${cap(moodOf(e))}`));
    head.append(when, mood);
    const dial = node("div", "ep-dial");
    dial.append(ring(e.peak_stress, e.mean_stress));
    const nums = node("div", "ep-nums");
    nums.append(node("p", "", `Peak intensity ${e.peak_stress}, mean ${e.mean_stress}`), node("p", "hint", "Intensity is how the cry sounds, not pain."));
    dial.append(nums);
    const guess = node("p", "ep-guess");
    if (e.confirmed) {
      guess.classList.add("confirmed");
      guess.append(node("span", "tick", "\u2713"), document.createTextNode(` ${name(e.confirmed)}, you confirmed`));
    } else if (e.need) {
      guess.textContent = `Best guess: ${name(e.need)}, ${Math.round((e.need_conf || 0) * 100)}% sure. A guess until you answer.`;
    } else {
      guess.textContent = "No clear guess for this cry.";
    }
    const ctx = contextText(e.context);
    const context = node("p", "ep-context hint", ctx ? `At the time: ${ctx}.` : "Nothing had been entered at the time.");
    body.append(head, dial, guess, context);
    if (!e.confirmed) {
      const ask = node("div", "ep-answer");
      ask.append(node("p", "ep-question", "What did your baby want?"));
      if (socketOpen()) {
        const row = node("div", "ep-buttons");
        for (const k of REASONS.concat(["unknown"])) {
          const b = node("button", "", name(k));
          b.type = "button";
          b.dataset.answer = k;
          b.addEventListener("click", () => answer(e, k, ask));
          row.append(b);
        }
        ask.append(row);
      } else {
        ask.append(node("p", "hint", "Start listening to answer."));
      }
      ask.append(node("p", "hint ep-status", ""));
      body.append(ask);
    }
  }
  function answer(e, k, ask) {
    const status = ask.querySelector(".ep-status");
    if (!socketOpen() || typeof sendFeedback !== "function") {
      if (status) status.textContent = "Start listening to answer.";
      return;
    }
    if (typeof feedbackEpisode !== "undefined") feedbackEpisode = e.id;     // app.js appends it to the frame
    ask.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    if (status) status.textContent = "Saving\u2026";
    sendFeedback(k);
  }
  function openEpisode(e, back) {
    if (!openSheet(`Cry at ${hhmm(e.start)}`, back)) return;
    shown = { episode: e, back: back || null };
    renderEpisode(e, back);
  }
  function openList(title, list, reason) {
    const body = el("episode-detail");
    if (!body || !openSheet(title)) return;
    shown = null;
    body.replaceChildren();
    delete body.dataset.episode;
    const intro = node("p", "hint ep-intro", reason
      ? `${plural(list.length, "cry", "cries")} with ${name(reason)} as the answer or the guess. Tap one for its details.`
      : `${plural(list.length, "cry", "cries")}. Tap one for its details.`);
    const ul = node("ul", "ep-list");
    for (const e of list.slice().reverse()) {
      const li = node("li");
      const b = node("button", "ep-row");
      b.type = "button";
      b.dataset.mood = moodOf(e);
      b.append(node("span", "shape", MOOD_SHAPE[moodOf(e)]), node("b", "when", hhmm(e.start)), node("span", "dur", duration(e.duration_s)),
        node("span", "need", e.confirmed ? `${name(e.confirmed)} \u2713` : e.need ? `Guess: ${name(e.need)}` : "No clear guess"),
        node("span", "peak", `peak ${e.peak_stress}`));
      b.addEventListener("click", () => openEpisode(e, () => openList(title, list, reason)));
      li.append(b);
      ul.append(li);
    }
    body.append(intro, ul);
  }
  function openById(id) {
    const e = today && today.episodes.find((x) => x.id === id);
    if (e) openEpisode(e);
    return !!e;
  }

  // ---- fetching and refreshing --------------------------------------------------------------------------
  let inflight = null;
  let pendingRefresh = null;
  async function fetchJson(path) {
    const res = await fetch(path, { headers: headers() });
    if (!res.ok) throw new Error(`${path}: ${res.status}`);
    return res.json();
  }
  function renderAll() {
    renderStrip(); renderHours(); renderReasons(); renderIntensity(); renderWeek();
    firstDraw = false;
    if (shown && today) {                                   // the open sheet follows the data (an answer just saved)
      const fresh = today.episodes.find((x) => x.id === shown.episode.id);
      if (fresh) { shown.episode = fresh; renderEpisode(fresh, shown.back); }
    }
  }
  async function refresh() {
    if (inflight) return inflight;
    inflight = (async () => {
      try {
        const [t, w] = await Promise.all([fetchJson("api/today"), fetchJson("api/week")]);
        today = t; week = w;
        if (weekPick) weekPick = w.days.find((d) => d.day === weekPick.day) || null;
      } catch (err) {
        // unreachable server: keep what is on screen; the captions explain the empty state
        if (!today) { today = null; week = null; }
      }
      renderAll();
    })();
    try { await inflight; } finally { inflight = null; }
  }
  function refreshSoon(ms = 150) {
    clearTimeout(pendingRefresh);
    pendingRefresh = setTimeout(() => refresh(), ms);
  }
  function todayVisible() {
    const panel = el("tab-today");
    if (!panel) return document.visibilityState !== "hidden";
    return document.visibilityState !== "hidden" && !panel.hidden && panel.getClientRects().length > 0;
  }

  document.addEventListener("bt:message", (event) => {
    const d = event.detail || {};
    if (d.episodes || d.feedback === "saved") refreshSoon();
    if (d.feedback && shown) {
      const status = document.querySelector("#episode-detail .ep-status");
      if (status) status.textContent = d.feedback === "saved" ? "Saved. Thank you." : d.feedback === "too_soon" ? "One answer every few seconds; try again shortly." : "That answer was not accepted.";
      if (d.feedback !== "saved") document.querySelectorAll("#episode-detail .ep-buttons button").forEach((b) => { b.disabled = false; });
    }
  });
  document.addEventListener("bt:tab", (event) => { if (event.detail && event.detail.tab === "today") refreshSoon(0); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && todayVisible()) refreshSoon(0); });
  setInterval(() => { if (todayVisible()) refresh(); }, REFRESH_MS);

  // Rows of the cry list (features.js builds them) and the stat tiles get their taps here.
  const list = el("episodes");
  if (list) {
    list.addEventListener("click", (event) => {
      const li = event.target.closest("li[data-id]");
      if (li && openById(li.dataset.id)) event.preventDefault();
    });
    list.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const li = event.target.closest("li[data-id]");
      if (li && openById(li.dataset.id)) event.preventDefault();
    });
    if (typeof MutationObserver !== "undefined") {
      new MutationObserver(() => list.querySelectorAll("li[data-id]").forEach((li) => { li.tabIndex = 0; li.setAttribute("role", "button"); })).observe(list, { childList: true });
    }
  }
  // The stat tiles scroll to their chart: nav.js does it through data-scroll; without nav.js, here.
  if (!(window.nav && typeof window.nav.openSheet === "function")) {
    const SCROLL_TO = { "stat-count": "chart-day", "stat-minutes": "chart-strip", "stat-avg": "chart-intensity" };
    for (const [stat, target] of Object.entries(SCROLL_TO)) {
      const tile = el(stat) && el(stat).closest(".stat");
      if (!tile) continue;
      tile.addEventListener("click", () => { const t = el(target); if (t) t.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "start" }); });
    }
  }

  // ---- theme changes --------------------------------------------------------------------------------------
  function retheme() {
    T = readTheme();
    patterns.clear();
    applyDefaults();
    for (const m of Object.values(mounts)) if (m.chart) { m.chart.destroy(); m.chart = null; }
    firstDraw = true;
    renderAll();
  }
  if (window.matchMedia) {
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => setTimeout(retheme, 0));
    matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", () => setTimeout(retheme, 0));
  }

  applyDefaults();
  renderAll();            // the empty states first, so the page never shows blank boxes
  refresh();

  window.charts = {
    refresh,
    pattern,
    theme: () => T,
    retheme,
    open: openById,
    openList,
    data: () => ({ today, week }),
    charts: () => Object.fromEntries(Object.entries(mounts).map(([k, m]) => [k, m.chart])),
  };
})();
