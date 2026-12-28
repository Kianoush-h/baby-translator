// Navigation shell: the four tabs (Live, Today, Baby, Settings), the sheets, the dock and the
// placement of the status pill and sentence. Works over the ids in docs/design/SPEC.md section 5
// and never touches the data: app.js, features.js, dashboard.js and samples.js keep writing to
// the same elements wherever the shell puts them.
//
//   window.nav = { go(tab), current(), openSheet(id, {title, back}), closeSheet(), on(event, fn), confirm(opts) }
//   events on document: "bt:tab" {tab}, "bt:sheet" {id, open}
//
// The URL hash carries the tab (#live, #today, #baby, #settings); the last tab is kept in
// localStorage "bt.tab". Motion goes through window.motion (motion.js) when it is loaded and is
// instant otherwise, or under prefers-reduced-motion.
(() => {
  const el = (id) => document.getElementById(id);
  const TABS = ["live", "today", "baby", "settings"];
  const STORE = "bt.tab";
  const LAPTOP = "(min-width: 960px)";
  const laptop = window.matchMedia ? matchMedia(LAPTOP) : { matches: false, addEventListener() {} };
  const reduced = () => (window.motion && window.motion.reduced) || (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);

  const emit = (name, detail) => document.dispatchEvent(new CustomEvent(name, { detail }));
  const tween = (target, vars, seconds) => {
    if (window.motion && typeof window.motion.tween === "function") return window.motion.tween(target, vars, seconds);
    const G = window.gsap;
    if (G && !reduced()) return G.to(target, Object.assign({ duration: seconds, ease: "power2.out", overwrite: "auto" }, vars));
    return null;
  };

  // ---- tabs ---------------------------------------------------------------------------------
  const tabs = {};
  for (const t of TABS) tabs[t] = { button: el(`nav-${t}`), panel: el(`tab-${t}`) };
  let current = null;

  function readHash() {
    const h = (location.hash || "").replace(/^#/, "").toLowerCase();
    return TABS.includes(h) ? h : null;
  }

  function go(tab, opts) {
    const o = opts || {};
    if (!TABS.includes(tab)) return;
    const was = current;
    current = tab;
    document.body.dataset.tab = tab;
    for (const t of TABS) {
      const { button, panel } = tabs[t];
      const on = t === tab;
      if (button) { button.setAttribute("aria-selected", on ? "true" : "false"); button.tabIndex = on ? 0 : -1; }
      if (panel) {
        if (on) {
          panel.hidden = false;
          // No clearProps here or below: GSAP's clearProps blurs the focused element in Chromium.
          if (was && was !== tab && !reduced()) tween(panel, { autoAlpha: 1, y: 0, duration: 0.2, startAt: { autoAlpha: 0, y: 8 }, onComplete: () => { panel.style.transform = ""; panel.style.opacity = ""; panel.style.visibility = ""; } }, 0.2);
        } else {
          panel.hidden = true;
        }
      }
    }
    if (el("dock")) el("dock").classList.toggle("compact", tab !== "live" && !laptop.matches);
    place();
    try { localStorage.setItem(STORE, tab); } catch (e) { /* private mode */ }
    if (!o.silent && location.hash !== `#${tab}`) {
      if (o.replace || !was) history.replaceState(null, "", `#${tab}`);
      else history.pushState(null, "", `#${tab}`);
    }
    if (tab === "live" && window.dash && typeof window.dash.redraw === "function") setTimeout(window.dash.redraw, 0);
    if (was !== tab) {
      if (o.focus && tabs[tab].button) tabs[tab].button.focus();
      emit("bt:tab", { tab, from: was });
      if (el("content") && was) el("content").scrollTop = 0;
      if (was) window.scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
    }
  }

  const tablist = el("tabbar");
  if (tablist) {
    tablist.addEventListener("click", (e) => {
      const b = e.target.closest("[data-tab]");
      if (b) go(b.dataset.tab);
    });
    // Arrow keys move between tabs (horizontal on phones, vertical in the sidebar); Home and End jump.
    tablist.addEventListener("keydown", (e) => {
      const i = TABS.indexOf(current);
      let next = null;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") next = TABS[(i + 1) % TABS.length];
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = TABS[(i - 1 + TABS.length) % TABS.length];
      else if (e.key === "Home") next = TABS[0];
      else if (e.key === "End") next = TABS[TABS.length - 1];
      if (next) { e.preventDefault(); go(next, { focus: true }); }
    });
  }
  window.addEventListener("hashchange", () => { const t = readHash(); if (t && t !== current) go(t, { silent: true }); });

  // Any element with data-go switches tab ("Open Today", "Log a moment").
  document.addEventListener("click", (e) => {
    const g = e.target.closest("[data-go]");
    if (g) { e.preventDefault(); go(g.dataset.go); }
    const s = e.target.closest("[data-sheet]");
    if (s) { e.preventDefault(); openSheet(s.dataset.sheet, {}, s); }
    const sc = e.target.closest("[data-scroll]");
    if (sc) { const target = el(sc.dataset.scroll); if (target) target.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "center" }); }
  });

  // ---- placement of the status pill and sentence ---------------------------------------------
  // Laptop: pill and sentence in the sidebar. Phone: the pill in the header while Live is open,
  // in the compact dock on the other tabs; the sentence under the hero on Live.
  function park(node, slot) {
    if (node && slot && node.parentNode !== slot) slot.appendChild(node);
  }
  function place() {
    const pill = el("status-pill");
    const status = el("status");
    if (laptop.matches) {
      park(pill, el("pill-slot-dock"));
      park(status, el("status-slot-side"));
    } else {
      park(pill, current === "live" ? el("pill-slot-top") : el("pill-slot-dock"));
      park(status, el("status-slot-live"));
    }
  }
  laptop.addEventListener("change", () => { place(); if (el("dock")) el("dock").classList.toggle("compact", current !== "live" && !laptop.matches); });

  // ---- sheets --------------------------------------------------------------------------------
  const sheet = el("sheet");
  const scrim = el("scrim");
  const title = el("sheet-title");
  const back = el("sheet-back");
  let openId = null;
  let opener = null;
  let confirmReject = null;     // set while the confirm sheet waits for an answer
  let backFn = null;
  let closing = null;

  function panes() { return sheet ? Array.from(sheet.querySelectorAll(".sheet-pane")) : []; }

  // openSheet(id, {title, back}) shows one pane; calling it again on the open pane just updates
  // the title and the back action (the episode sheet goes from a list to one cry this way).
  function openSheet(id, opts, from) {
    const o = opts || {};
    const pane = el(id);
    if (!sheet || !pane || !pane.classList.contains("sheet-pane")) return false;
    if (closing) { closing.kill && closing.kill(); closing = null; }
    const already = openId === id && !sheet.hidden;
    if (!already) {
      if (openId && openId !== id) emit("bt:sheet", { id: openId, open: false });
      opener = from || (document.activeElement && document.activeElement !== document.body ? document.activeElement : null);
      for (const p of panes()) p.hidden = p !== pane;
      openId = id;
    }
    if (title) title.textContent = o.title || pane.dataset.title || "";
    backFn = typeof o.back === "function" ? o.back : null;
    if (back) back.hidden = !backFn;
    if (!already) {
      sheet.hidden = false;
      if (scrim) scrim.hidden = false;
      document.body.classList.add("sheet-open");
      sheet.scrollTop = 0;
      if (!reduced() && window.gsap) {
        const G = window.gsap;
        const drawer = laptop.matches;
        G.fromTo(sheet, drawer ? { xPercent: 100, yPercent: 0 } : { yPercent: 100, xPercent: 0 }, { xPercent: 0, yPercent: 0, duration: 0.32, ease: "power3.out", onComplete: () => { sheet.style.transform = ""; } });
        if (scrim) G.fromTo(scrim, { opacity: 0 }, { opacity: 1, duration: 0.2, onComplete: () => { scrim.style.opacity = ""; } });
      }
      const focusTarget = sheet.querySelector(".sheet-pane:not([hidden]) [data-autofocus]") || el("sheet-close");
      if (focusTarget) setTimeout(() => focusTarget.focus({ preventScroll: true }), 0);
      emit("bt:sheet", { id, open: true });
    }
    return true;
  }

  function finishClose() {
    if (!sheet) return;
    sheet.hidden = true;
    if (scrim) scrim.hidden = true;
    document.body.classList.remove("sheet-open");
    for (const p of panes()) p.hidden = true;
    const id = openId;
    openId = null;
    backFn = null;
    const o = opener;
    opener = null;
    if (o && typeof o.focus === "function" && document.contains(o)) o.focus({ preventScroll: true });
    if (id) emit("bt:sheet", { id, open: false });
  }

  function closeSheet() {
    if (!sheet || sheet.hidden || closing) return;
    // Closing the confirmation sheet by hand hides the panel too, so the next question re-opens it.
    if (openId === "sheet-feedback") { const panel = el("feedback"); if (panel && !panel.hidden) panel.hidden = true; }
    if (openId === "sheet-confirm" && confirmReject) { const r = confirmReject; confirmReject = null; r(); }
    if (!reduced() && window.gsap) {
      const G = window.gsap;
      const away = laptop.matches ? { xPercent: 100 } : { yPercent: 100 };
      closing = G.to(sheet, Object.assign(away, { duration: 0.22, ease: "power2.in", onComplete: () => { closing = null; sheet.style.transform = ""; finishClose(); } }));
      if (scrim) G.to(scrim, { opacity: 0, duration: 0.2, onComplete: () => { scrim.style.opacity = ""; } });
    } else {
      finishClose();
    }
  }

  if (el("sheet-close")) el("sheet-close").addEventListener("click", () => closeSheet());
  if (scrim) scrim.addEventListener("click", () => closeSheet());
  if (back) back.addEventListener("click", () => { if (backFn) backFn(); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && sheet && !sheet.hidden) { e.preventDefault(); closeSheet(); }
    // Keep the tab key inside the open sheet.
    if (e.key === "Tab" && sheet && !sheet.hidden) {
      // Only HTML controls that are shown: the sheet is position fixed, so offsetParent is no test, and
      // <use href> inside the icons must not count as links.
      const focusable = Array.from(sheet.querySelectorAll("button:not(:disabled), a[href], input:not([disabled]), summary, [tabindex]:not([tabindex='-1'])"))
        .filter((n) => n instanceof HTMLElement && !n.closest("[hidden]") && n.getClientRects().length > 0);
      if (!focusable.length) return;
      const first = focusable[0], last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });

  // Swipe down on the head closes the sheet on phones.
  const head = sheet ? sheet.querySelector(".sheet-head") : null;
  if (head && window.PointerEvent) {
    let startY = null;
    head.addEventListener("pointerdown", (e) => { if (!laptop.matches && !e.target.closest("button")) { startY = e.clientY; head.setPointerCapture(e.pointerId); } });
    head.addEventListener("pointermove", (e) => {
      if (startY === null) return;
      const dy = Math.max(0, e.clientY - startY);
      sheet.style.transform = `translateY(${dy}px)`;
    });
    const end = (e) => {
      if (startY === null) return;
      const dy = e.clientY - startY;
      startY = null;
      sheet.style.transform = "";
      if (dy > 80) closeSheet();
    };
    head.addEventListener("pointerup", end);
    head.addEventListener("pointercancel", end);
  }

  // The confirmation panel: features.js toggles #feedback's hidden attribute; the sheet follows.
  const panel = el("feedback");
  if (panel && typeof MutationObserver !== "undefined") {
    new MutationObserver(() => {
      if (!panel.hidden) openSheet("sheet-feedback");
      else if (openId === "sheet-feedback") closeSheet();
    }).observe(panel, { attributes: true, attributeFilter: ["hidden"] });
  }

  // confirm({title, text, ok, danger}) resolves true on Yes, false on Cancel, Close, Escape or the scrim.
  function confirm(opts) {
    const o = opts || {};
    return new Promise((resolve) => {
      const ok = el("confirm-ok"), cancel = el("confirm-cancel"), text = el("confirm-text");
      if (!ok || !cancel) { resolve(false); return; }
      if (text) text.textContent = o.text || "";
      ok.textContent = o.ok || "Yes";
      ok.classList.toggle("danger", !!o.danger);
      const done = (value) => { ok.onclick = null; cancel.onclick = null; confirmReject = null; resolve(value); if (value) closeSheet(); };
      ok.onclick = () => done(true);
      cancel.onclick = () => closeSheet();
      confirmReject = () => done(false);
      openSheet("sheet-confirm", { title: o.title || "Are you sure?" });
    });
  }

  // ---- today mirror on Live -------------------------------------------------------------------
  const summary = el("today-summary");
  const mirror = el("today-mirror");
  if (summary && mirror) {
    const copy = () => { mirror.textContent = summary.textContent; mirror.classList.toggle("now", summary.classList.contains("now")); };
    copy();
    if (typeof MutationObserver !== "undefined") new MutationObserver(copy).observe(summary, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["class"] });
  }

  // ---- today's date in the panel head --------------------------------------------------------
  const date = el("today-date");
  if (date) {
    const write = () => { date.textContent = new Date().toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" }); };
    write();
    setInterval(write, 60000);
  }

  // ---- public surface -----------------------------------------------------------------------
  window.nav = {
    go,
    current: () => current,
    openSheet: (id, opts) => openSheet(id, opts),
    closeSheet,
    confirm,
    sheet: () => (sheet && !sheet.hidden ? openId : null),
    on(event, fn) { document.addEventListener(event, fn); return () => document.removeEventListener(event, fn); },
  };

  // ---- start -------------------------------------------------------------------------------
  let first = readHash();
  if (!first) { try { first = localStorage.getItem(STORE); } catch (e) { first = null; } }
  go(TABS.includes(first) ? first : "live", { replace: true });
})();
