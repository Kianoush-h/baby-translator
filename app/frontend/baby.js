// Baby and Settings tabs (docs/design/SPEC.md, section 4): the baby's name, the learning ring,
// the context rows with their "ago" text, "Delete my data" with its confirmation, and the About
// card. Everything else on those tabs is driven by app.js, features.js and dashboard.js over the
// ids they already use; this file only adds to the elements POLISH owns.
(() => {
  const el = (id) => document.getElementById(id);
  const M = window.motion || null;
  const headers = () => (typeof AUTH_HEADERS !== "undefined" ? AUTH_HEADERS : {});
  const tween = (target, vars, seconds) => (M ? M.tween(target, vars, seconds) : null);
  const toast = (text) => { if (M && M.toast) M.toast(text); };

  // ---- name: kept on this phone only; the Live hero asks "Is Mina crying?" when set ------------
  const NAME_KEY = "bt.baby.name";
  const nameInput = el("baby_name");
  function readName() {
    try { return (localStorage.getItem(NAME_KEY) || "").trim(); } catch (err) { return ""; }
  }
  function saveName(value) {
    try { if (value) localStorage.setItem(NAME_KEY, value); else localStorage.removeItem(NAME_KEY); } catch (err) { /* private mode: this visit only */ }
  }
  function applyName(value) {
    const name = (value || "").trim();
    const heading = el("h-cry");
    if (heading) heading.textContent = name ? `Is ${name} crying?` : "Crying";
    const title = document.querySelector("#tab-baby .panel-title");
    if (title) title.textContent = name || "Baby";
    const hint = el("profile-hint");
    if (hint) hint.textContent = name ? `${name}'s name stays on this phone; it is never sent anywhere.` : "Optional. The name stays on this phone; the age helps the guess, since a newborn and a one-year-old cry for different reasons.";
  }
  if (nameInput) {
    nameInput.value = readName();
    applyName(nameInput.value);
    nameInput.addEventListener("input", () => { saveName(nameInput.value.trim()); applyName(nameInput.value); });
    nameInput.addEventListener("change", () => { nameInput.value = nameInput.value.trim(); saveName(nameInput.value); applyName(nameInput.value); if (nameInput.value) toast("Saved"); });
    nameInput.addEventListener("keydown", (e) => { if (e.key === "Enter") nameInput.blur(); });
  }

  // ---- learning ring: confirmations toward `needed`, the sentence app.js writes into #learning ---
  const ring = el("learning-ring");
  const arc = el("learning-arc");
  const count = el("learning-count");
  const word = el("learning-word");
  const short = el("learning-short");
  const learningLine = el("learning");
  const EMPTY_LEARNING = "Answer the question after a cry; from 20 answers the guess is learnt from your baby. Expect about 40 percent right then (33 by chance).";
  let lastLearning = null;

  function setLearning(l) {
    if (!l || l.confirmations === undefined) return;
    lastLearning = l;
    const needed = Number(l.needed) || 20;
    const n = Math.max(0, Number(l.confirmations) || 0);
    const pct = Math.min(100, (n / needed) * 100);
    if (ring) ring.dataset.state = l.personal ? "learnt" : n > 0 ? "learning" : "quiet";
    if (arc) { if (M && M.arc) M.arc(arc, pct); else arc.setAttribute("stroke-dashoffset", String(100 - pct)); }
    if (count) count.textContent = l.personal ? String(n) : `${n} of ${needed}`;
    if (word) word.textContent = l.personal ? (n === 1 ? "answer, learnt" : "answers, learnt") : n === 1 ? "answer" : "answers";
    if (short) short.textContent = l.personal ? `Learnt from ${n} answer${n === 1 ? "" : "s"}` : `Learning: ${n} of ${needed}`;
    if (ring) ring.setAttribute("aria-label", l.personal ? `Learnt from ${n} confirmations` : `${n} of ${needed} confirmations`);
  }
  // app.js clears #learning when a message carries no learning dict; the first-run sentence comes back then.
  if (learningLine && typeof MutationObserver !== "undefined") {
    new MutationObserver(() => { if (!learningLine.textContent.trim()) learningLine.textContent = EMPTY_LEARNING; }).observe(learningLine, { childList: true, characterData: true, subtree: true });
  }
  document.addEventListener("bt:message", (event) => { const d = event.detail; if (d && d.learning) setLearning(d.learning); });

  // ---- context rows: Fed, Asleep or awake, Diaper, with "ago" from the hour fields ------------------
  // features.js keeps the hour inputs up to date from the moments it stores and rewrites
  // #moments-status every time; the rows follow that and tick every 15 s.
  const rows = {
    fed: document.querySelector('.ctx[data-ctx="fed"]'),
    sleep: document.querySelector('.ctx[data-ctx="sleep"]'),
    diaper: document.querySelector('.ctx[data-ctx="diaper"]'),
  };
  const sleepLabel = document.querySelector('[data-ctx-label="sleep"]');
  const contextEmpty = el("context-empty");

  function hours(id) {
    const n = el(id);
    if (!n || n.value === "") return null;
    const v = Number(n.value);
    return isFinite(v) ? v : null;
  }
  function ago(h) {
    if (h === null) return "";
    if (h < 1) return `${Math.round(h * 60)} min ago`;
    return `${Math.round(h * 10) / 10} h ago`;
  }
  function since(h) {
    if (h === null) return "";
    if (h < 1) return `${Math.round(h * 60)} min`;
    return `${Math.round(h * 10) / 10} h`;
  }
  function refreshContext() {
    const asleep = !!(el("asleep") && el("asleep").checked);
    const fed = hours("hours_since_feed");
    const diaper = hours("hours_since_diaper");
    const awake = hours("hours_awake");
    if (rows.fed) rows.fed.textContent = ago(fed);
    if (rows.diaper) rows.diaper.textContent = ago(diaper);
    if (rows.sleep) rows.sleep.textContent = asleep ? "asleep now" : awake === null ? "" : `awake ${since(awake)}`;
    if (sleepLabel) sleepLabel.textContent = asleep ? "Asleep" : awake === null ? "Asleep or awake" : "Awake";
    const logged = fed !== null || diaper !== null || asleep || awake !== null;
    if (contextEmpty) contextEmpty.hidden = logged;
  }
  for (const id of ["hours_since_feed", "hours_awake", "hours_since_diaper", "asleep", "teething_or_vaccine"]) {
    const n = el(id);
    if (n) n.addEventListener("change", () => setTimeout(refreshContext, 0));
  }
  for (const b of document.querySelectorAll(".moments button")) b.addEventListener("click", () => setTimeout(refreshContext, 0));
  const momentsStatus = el("moments-status");
  if (momentsStatus && typeof MutationObserver !== "undefined") {
    new MutationObserver(() => refreshContext()).observe(momentsStatus, { childList: true, characterData: true, subtree: true });
  }
  setTimeout(refreshContext, 0);
  setInterval(refreshContext, 15000);

  // ---- delete my data: a confirmation sheet, then DELETE /api/feedback ------------------------------
  const deleteButton = el("delete-data");
  const privacyStatus = el("privacy-status");
  if (deleteButton) {
    deleteButton.addEventListener("click", async () => {
      const text = "This removes every confirmation and the seconds of audio saved with each one from this server. The model forgets your baby and starts again from the general guess. Today's cry list stays.";
      let ok = false;
      if (window.nav && typeof window.nav.confirm === "function") ok = await window.nav.confirm({ title: "Delete my data?", text, ok: "Delete", danger: true });
      else ok = window.confirm(text);
      if (!ok) return;
      deleteButton.disabled = true;
      if (privacyStatus) privacyStatus.textContent = "Deleting…";
      try {
        const res = await fetch("api/feedback", { method: "DELETE", headers: headers() });
        const body = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(String(res.status));
        const removed = body.deleted && typeof body.deleted === "object" ? Number(body.deleted.records) || 0 : Number(body.deleted) || 0;
        if (privacyStatus) privacyStatus.textContent = `Deleted. The model starts again.${removed ? ` ${removed} confirmation${removed === 1 ? "" : "s"} removed.` : ""}`;
        toast("Deleted");
        if (body.learning) {
          setLearning(body.learning);
          if (learningLine && typeof learningText === "function") learningLine.textContent = learningText(body.learning) || EMPTY_LEARNING;
        }
        if (typeof feedbackCount !== "undefined") feedbackCount = 0;     // app.js's running count
        document.dispatchEvent(new CustomEvent("bt:message", { detail: { feedback: "deleted", count: 0, learning: body.learning || null } }));
      } catch (err) {
        if (privacyStatus) privacyStatus.textContent = "Could not delete. Is the server running?";
      }
      deleteButton.disabled = false;
    });
  }

  // ---- about: the version and the learning state from /api/health, the certificate when https ------
  const version = el("about-version");
  const cert = el("about-cert");
  if (cert) cert.hidden = location.protocol !== "https:";
  fetch("api/health", { headers: headers() })
    .then((r) => (r.ok ? r.json() : null))
    .then((h) => {
      if (!h) return;
      if (version && h.version) version.textContent = `Baby Translator ${h.version}`;
      if (h.learning) {
        setLearning(h.learning);
        if (learningLine && typeof learningText === "function" && !lastLearningText()) learningLine.textContent = learningText(h.learning) || EMPTY_LEARNING;
      }
    })
    .catch(() => { /* the About card keeps its default text */ });
  function lastLearningText() { return learningLine && learningLine.textContent.trim() !== EMPTY_LEARNING ? learningLine.textContent.trim() : ""; }

  window.baby = { name: readName, learning: () => lastLearning, refreshContext };
})();
