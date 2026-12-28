// Motion: one rule for the whole page (docs/design/SPEC.md, section 6, Motion). GSAP
// (vendor/gsap.min.js) drives the tweens when it is present; without it every call sets the
// end values at once, and under prefers-reduced-motion every duration is 0 (gsap.matchMedia,
// or window.matchMedia when GSAP is missing), so the page behaves the same in all three cases.
// nav.js, charts.js, baby.js and the sheets call window.motion; dashboard.js keeps its own
// equivalent tween for the gauges it already animates.
(() => {
  const G = window.gsap || null;

  // Durations in seconds and eases, from the spec. Chart.js reads `chart` and `chartUpdate`.
  const D = {
    value: 0.4, counter: 0.35, marker: 0.35, bar: 0.35,
    tabOut: 0.12, tabIn: 0.2, tabIcon: 0.2,
    sheetIn: 0.32, scrim: 0.2, sheetOut: 0.22,
    chart: 0.4, chartUpdate: 0.25,
    pulse: 1.4, press: 0.15, tick: 0.2, row: 0.3, stagger: 0.04, staggerMax: 12, toast: 3,
  };
  const E = { value: "power2.out", sheetIn: "power3.out", sheetOut: "power2.in", pulse: "power1.out" };

  // ---- reduced motion ------------------------------------------------------------------
  // `scale` is 1 normally and 0 under prefers-reduced-motion; every duration is multiplied by it.
  let scale = 1;
  const listeners = new Set();
  function setScale(v) {
    if (scale === v) return;
    scale = v;
    document.documentElement.classList.toggle("reduced-motion", v === 0);
    for (const fn of listeners) { try { fn(v === 0); } catch (err) { /* a listener must not stop the others */ } }
  }
  if (G && G.matchMedia) {
    G.matchMedia().add("(prefers-reduced-motion: reduce)", () => { setScale(0); return () => setScale(1); });
  } else if (window.matchMedia) {
    const mq = matchMedia("(prefers-reduced-motion: reduce)");
    setScale(mq.matches ? 0 : 1);
    if (mq.addEventListener) mq.addEventListener("change", () => setScale(mq.matches ? 0 : 1));
  }
  const live = () => !!G && scale > 0;

  // ---- the one primitive ------------------------------------------------------------------
  // Tween `vars` on a DOM element or a plain object; without GSAP, or reduced, the end values
  // are applied at once and the callbacks still run.
  function tween(target, vars, seconds) {
    if (!target) return null;
    if (live()) return G.to(target, Object.assign({ duration: (seconds === undefined ? D.value : seconds) * scale, ease: E.value, overwrite: "auto" }, vars));
    settle(target, vars);
    return null;
  }

  const SKIP = new Set(["duration", "ease", "overwrite", "onUpdate", "onComplete", "onStart", "stagger", "delay", "repeat", "yoyo", "clearProps", "transformOrigin", "immediateRender"]);
  function settle(target, vars) {
    const targets = Array.isArray(target) || target instanceof NodeList ? Array.from(target) : [target];
    for (const t of targets) {
      for (const [key, value] of Object.entries(vars)) {
        if (SKIP.has(key)) continue;
        if (key === "attr") { for (const [a, v] of Object.entries(value)) t.setAttribute(a, v); continue; }
        if (t instanceof Element) applyStyle(t, key, value);
        else t[key] = value;
      }
      if (vars.clearProps && t instanceof Element) {
        for (const p of String(vars.clearProps).split(",")) {
          const prop = p.trim();
          if (prop === "all") t.removeAttribute("style");
          else if (prop) t.style[prop === "transform" ? "transform" : prop] = "";
        }
      }
    }
    if (vars.onStart) vars.onStart();
    if (vars.onUpdate) vars.onUpdate();
    if (vars.onComplete) vars.onComplete();
  }

  function applyStyle(node, key, value) {
    const tf = node.__motionTf || (node.__motionTf = {});
    switch (key) {
      case "autoAlpha": node.style.opacity = value; node.style.visibility = value ? "visible" : "hidden"; return;
      case "opacity": node.style.opacity = value; return;
      case "x": case "y": case "scale": case "scaleX": case "scaleY": case "rotation":
        tf[key] = value;
        node.style.transform = transformOf(tf);
        return;
      case "xPercent": case "yPercent":
        tf[key] = value;
        node.style.transform = transformOf(tf);
        return;
      case "height": case "width": node.style[key] = typeof value === "number" ? `${value}px` : value; return;
      default: node.style[key] = value;
    }
  }
  function transformOf(tf) {
    const parts = [];
    if (tf.xPercent || tf.yPercent) parts.push(`translate(${tf.xPercent || 0}%, ${tf.yPercent || 0}%)`);
    if (tf.x || tf.y) parts.push(`translate(${tf.x || 0}px, ${tf.y || 0}px)`);
    if (tf.rotation) parts.push(`rotate(${tf.rotation}deg)`);
    if (tf.scale !== undefined && tf.scale !== 1) parts.push(`scale(${tf.scale})`);
    if (tf.scaleX !== undefined) parts.push(`scaleX(${tf.scaleX})`);
    if (tf.scaleY !== undefined) parts.push(`scaleY(${tf.scaleY})`);
    return parts.join(" ");
  }

  // A promise that settles when a tween ends (at once without GSAP).
  function done(tw) {
    return new Promise((resolve) => {
      if (tw && typeof tw.then === "function") tw.then(() => resolve());
      else if (tw && tw.eventCallback) tw.eventCallback("onComplete", () => resolve());
      else resolve();
    });
  }

  // ---- values: counters, arcs, markers, bars -----------------------------------------------
  // A number that counts towards its new value; `format` turns the running value into text.
  function counter(node, options = {}) {
    const state = { v: Number(options.start) || 0 };
    const digits = options.digits || 0;
    const format = options.format || ((v) => v.toFixed(digits));
    if (node) node.textContent = format(state.v);
    return {
      set(value, seconds = D.counter) {
        tween(state, { v: Number(value) || 0, onUpdate: () => { if (node) node.textContent = format(state.v); } }, seconds);
      },
      value: () => state.v,
    };
  }

  // An SVG arc drawn with pathLength="100": `pct` of it is shown.
  function arc(path, pct, seconds = D.value) {
    const p = Math.max(0, Math.min(100, Number(pct) || 0));
    return tween(path, { attr: { "stroke-dashoffset": 100 - p } }, seconds);
  }

  // A marker positioned along its track: `fraction` 0 to 1 becomes `left` in percent.
  function marker(node, fraction, seconds = D.marker) {
    if (!node) return null;
    const state = node.__motionPos || (node.__motionPos = { p: parseFloat(node.style.left) / 100 || 0 });
    return tween(state, { p: Math.max(0, Math.min(1, Number(fraction) || 0)), onUpdate: () => { node.style.left = `${state.p * 100}%`; } }, seconds);
  }

  // A horizontal fill scaled from the left: `fraction` 0 to 1.
  function bar(fill, fraction, seconds = D.bar) {
    return tween(fill, { scaleX: Math.max(0, Math.min(1, Number(fraction) || 0)), transformOrigin: "left center" }, seconds);
  }

  // ---- lists: rows entering 40 ms apart, 12 at most ---------------------------------------
  function stagger(nodes, vars = {}) {
    const list = Array.from(nodes || []).filter((n) => n instanceof Element).slice(0, D.staggerMax);
    if (!list.length) return null;
    if (!live()) { for (const n of list) { n.style.opacity = ""; n.style.transform = ""; n.style.visibility = ""; } return null; }
    return G.from(list, Object.assign({ autoAlpha: 0, y: 8, duration: D.row * scale, ease: E.value, stagger: D.stagger * scale, clearProps: "transform,opacity,visibility" }, vars));
  }

  // ---- tabs ------------------------------------------------------------------------------------
  // Outgoing panel fades 120 ms; the incoming one fades and rises 8 px over 200 ms. nav.js hides
  // and shows the panels itself; these only animate what is visible.
  function tabOut(panel) {
    if (!panel) return Promise.resolve();
    if (!live()) return Promise.resolve();
    return done(G.to(panel, { autoAlpha: 0, duration: D.tabOut * scale, ease: "power1.in", overwrite: "auto" }));
  }
  function tabIn(panel) {
    if (!panel) return Promise.resolve();
    if (!live()) { panel.style.opacity = ""; panel.style.transform = ""; panel.style.visibility = ""; return Promise.resolve(); }
    return done(G.fromTo(panel, { autoAlpha: 0, y: 8 }, { autoAlpha: 1, y: 0, duration: D.tabIn * scale, ease: E.value, overwrite: "auto", clearProps: "transform,opacity,visibility" }));
  }
  // The tab icon scales 1 to 1.12 to 1 over 200 ms.
  function tabIcon(icon) {
    if (!icon || !live()) return null;
    return G.fromTo(icon, { scale: 1 }, { scale: 1.12, duration: (D.tabIcon / 2) * scale, yoyo: true, repeat: 1, ease: "power1.inOut", overwrite: "auto", clearProps: "transform" });
  }

  // ---- sheets ----------------------------------------------------------------------------------
  // In: 320 ms power3.out from 100 % translateY, scrim 200 ms. Out: 220 ms power2.in. On laptops
  // the sheet is a right drawer: pass { axis: "x" } and it slides from 100 % translateX instead.
  // The caller shows the elements before `sheetIn` and hides them after `sheetOut` resolves.
  function sheetIn(sheet, scrim, options = {}) {
    const axis = options.axis === "x" ? "xPercent" : "yPercent";
    if (!live()) {
      if (sheet) { sheet.style.transform = ""; sheet.style.opacity = ""; sheet.style.visibility = ""; }
      if (scrim) { scrim.style.opacity = ""; scrim.style.visibility = ""; }
      return Promise.resolve();
    }
    const tl = G.timeline({ defaults: { overwrite: "auto" } });
    if (scrim) tl.fromTo(scrim, { autoAlpha: 0 }, { autoAlpha: 1, duration: D.scrim * scale, ease: "power1.out", clearProps: "opacity,visibility" }, 0);
    if (sheet) tl.fromTo(sheet, { [axis]: 100, autoAlpha: 1 }, { [axis]: 0, duration: D.sheetIn * scale, ease: E.sheetIn, clearProps: "transform,opacity,visibility" }, 0);
    return done(tl);
  }
  function sheetOut(sheet, scrim, options = {}) {
    const axis = options.axis === "x" ? "xPercent" : "yPercent";
    if (!live()) return Promise.resolve();
    const tl = G.timeline({ defaults: { overwrite: "auto" } });
    if (sheet) tl.to(sheet, { [axis]: 100, duration: D.sheetOut * scale, ease: E.sheetOut }, 0);
    if (scrim) tl.to(scrim, { autoAlpha: 0, duration: D.sheetOut * scale, ease: "power1.in" }, 0);
    return done(tl).then(() => {
      // leave the elements clean for the next open, whatever hides them
      if (sheet) G.set(sheet, { clearProps: "transform,opacity,visibility" });
      if (scrim) G.set(scrim, { clearProps: "opacity,visibility" });
    });
  }

  // ---- press feedback ---------------------------------------------------------------------------
  // The element scales to 0.97 and back over 150 ms. Under reduced motion nothing moves (the tick
  // or the state change is the feedback). `bind` adds it by delegation to every tappable element.
  const TAPPABLE = "button, [role=tab], a.button, summary, label.switch, .context-row, .moments button, .stat, .sample";
  function press(node) {
    if (!node || !live()) return null;
    return G.fromTo(node, { scale: 1 }, { scale: 0.97, duration: (D.press / 2) * scale, yoyo: true, repeat: 1, ease: "power1.inOut", overwrite: "auto", clearProps: "transform" });
  }
  let bound = false;
  function bind(root = document) {
    if (bound) return;
    bound = true;
    root.addEventListener("pointerdown", (event) => {
      if (event.button !== undefined && event.button !== 0) return;
      const target = event.target instanceof Element ? event.target.closest(TAPPABLE) : null;
      if (!target || target.disabled || target.getAttribute("aria-disabled") === "true") return;
      press(target);
    }, { passive: true });
    root.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const target = event.target instanceof Element ? event.target.closest(TAPPABLE) : null;
      if (target && target.tagName !== "INPUT") press(target);
    });
  }

  // The tick on a quick-action tile fades in over 200 ms.
  function tick(node) {
    if (!node) return null;
    return tween(node, { autoAlpha: 1 }, D.tick);
  }

  // ---- the cry pulse: the only repeating animation on the page -----------------------------------
  // A ring around the crying ring that breathes over 1.4 s; a still ring at half opacity when reduced.
  function pulse(node, options = {}) {
    if (!node) return { kill() {} };
    const from = options.from === undefined ? 52 : options.from;
    const to = options.to === undefined ? 60 : options.to;
    const rest = options.rest === undefined ? 56 : options.rest;
    if (!live()) {
      node.style.opacity = "0.5";
      node.setAttribute("r", String(rest));
      return { kill() { node.style.opacity = "0"; node.setAttribute("r", String(rest)); } };
    }
    const tw = G.fromTo(node, { attr: { r: from }, opacity: 0.55 }, { attr: { r: to }, opacity: 0, duration: D.pulse, ease: E.pulse, repeat: -1 });
    return { kill() { tw.kill(); node.style.opacity = "0"; node.setAttribute("r", String(rest)); } };
  }

  // ---- toast: three seconds above the dock ("Saved", "Deleted") ----------------------------------
  let toastNode = null;
  let toastTimer = null;
  function toast(text) {
    if (!toastNode) {
      toastNode = document.createElement("div");
      toastNode.className = "toast";
      toastNode.setAttribute("role", "status");
      toastNode.hidden = true;
      document.body.appendChild(toastNode);
    }
    clearTimeout(toastTimer);
    toastNode.textContent = text;
    toastNode.hidden = false;
    if (live()) G.fromTo(toastNode, { autoAlpha: 0, y: 8 }, { autoAlpha: 1, y: 0, duration: D.tabIn * scale, ease: E.value, overwrite: "auto" });
    toastTimer = setTimeout(() => {
      const hide = () => { toastNode.hidden = true; if (G) G.set(toastNode, { clearProps: "transform,opacity,visibility" }); };
      if (live()) G.to(toastNode, { autoAlpha: 0, duration: D.tabOut * scale, ease: "power1.in", onComplete: hide });
      else hide();
    }, D.toast * 1000);
  }

  // ---- public surface -------------------------------------------------------------------------------
  window.motion = {
    get reduced() { return scale === 0; },
    get gsap() { return G; },
    D, E,
    tween, settle, counter, arc, marker, bar, stagger,
    tabOut, tabIn, tabIcon,
    sheetIn, sheetOut,
    press, bind, tick, pulse, toast,
    // Chart.js reads this: 400 ms easeOutQuart on the first draw, 250 ms on updates, off when reduced.
    chartAnimation(update) { return scale === 0 ? false : { duration: (update ? D.chartUpdate : D.chart) * 1000, easing: "easeOutQuart" }; },
    onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => bind());
  else bind();
})();
