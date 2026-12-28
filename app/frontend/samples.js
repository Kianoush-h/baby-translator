// Test sounds: the server lists short CC-licensed clips at GET /api/samples (cries and sounds
// that are not cries). "Play" plays a clip through the speakers, so the microphone path is
// tested end to end; "Send to the app" decodes the clip, brings it to 16 kHz, loops it to about
// eight seconds and pushes one 1 s frame per second through app.js's own sender (window.btFeed),
// so the indicators, the timeline and the confirmation panel all react without a microphone.
// A cry is followed by quiet frames so the episode closes and the question appears.
(() => {
  const el = (id) => document.getElementById(id);
  const list = el("sample-list");
  if (!list) return;
  const note = el("sample-note");
  const runBox = el("sample-run");
  const runStatus = el("sample-status");
  const progress = el("sample-progress");
  const progressFill = progress ? progress.querySelector(".progress-fill") : null;
  const stopButton = el("sample-stop");
  // The compact bar in the dock (phones only): the sheet folds into it while a sample is sent.
  const dock = el("dock");
  const dockBar = el("dock-sample");
  const dockText = el("dock-sample-text");
  const dockProgress = el("dock-sample-progress");
  const dockFill = dockProgress ? dockProgress.querySelector(".progress-fill") : null;
  const dockOpen = el("dock-sample-open");
  const dockStop = el("dock-sample-stop");
  const laptop = window.matchMedia ? matchMedia("(min-width: 960px)") : { matches: false, addEventListener() {} };
  const phone = () => !laptop.matches;
  let folded = false;               // the sheet was closed for the bar and comes back when the run ends
  const headers = typeof AUTH_HEADERS !== "undefined" ? AUTH_HEADERS : {};
  const RATE = 16000;
  const LOOP_S = 8;                 // seconds of sound sent
  const QUIET_AFTER = { cry: 12, not: 2 };   // quiet seconds after it: a cry needs 10 s of quiet to close
  const OPEN_WAIT_MS = 15000;
  const G = window.gsap || null;
  const reduced = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  let run = null;                   // the sample being sent: { timer, cancelled }
  let player = null;                // the Audio element playing through the speakers
  const playBox = el("sample-play");
  const playStatus = el("sample-play-status");
  const playProgress = el("sample-play-progress");
  const playFill = playProgress ? playProgress.querySelector(".progress-fill") : null;
  const playError = el("sample-play-error");
  let playTimer = null;

  async function load() {
    try {
      const res = await fetch("api/samples", { headers });
      if (!res.ok) throw new Error(String(res.status));
      const body = await res.json();
      render(Array.isArray(body.samples) ? body.samples : []);
    } catch (err) {
      note.textContent = "No sample sounds on this server.";
    }
  }

  function button(cls, icon, text, label) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = cls;
    b.innerHTML = `<svg class="icon" aria-hidden="true"><use href="#${icon}"/></svg><span>${text}</span>`;
    if (label) b.setAttribute("aria-label", label);
    return b;
  }

  function render(samples) {
    if (!samples.length) { note.textContent = "No sample sounds on this server."; return; }
    note.textContent = `Each clip is about ${samples[0].seconds || 3} seconds; sending loops it to ${LOOP_S} seconds, one second at a time, then adds a few quiet seconds so the cry ends and the question appears.`;
    list.replaceChildren(...samples.map((s) => {
      const li = document.createElement("li");
      li.className = "sample";
      li.dataset.kind = s.kind;
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = s.label;
      const kind = document.createElement("span");
      kind.className = "kind";
      kind.textContent = s.kind === "cry" ? "cry" : "not a cry";
      name.append(kind);
      const play = button("secondary", "i-play", "Play", `Play ${s.label} through the speakers`);
      const send = button("primary", "i-send", "Send", `Send ${s.label} to the app`);
      play.addEventListener("click", () => playAloud(s, play));
      send.addEventListener("click", () => sendToApp(s));
      const credit = document.createElement("p");
      credit.className = "credit";
      credit.textContent = s.credit ? `Credit: ${s.credit}` : "";
      li.append(name, play, send, credit);
      return li;
    }));
  }

  // Through the speakers: the microphone, if it is on, hears it like any sound in the room. The state
  // is shown in words and a bar, since speaker output cannot be checked without a device
  // (docs/PHONE-TEST.md): playing, played, or why it did not play (an autoplay block, no output).
  async function playAloud(sample, control) {
    stopAloud();
    const seconds = Number(sample.seconds) || 3;
    let a = null;
    try {
      const res = await fetch(sample.url, { headers });
      if (!res.ok) throw new Error(String(res.status));
      const url = URL.createObjectURL(await res.blob());
      a = new Audio(url);
      player = a;
      const secs = () => Math.round((isFinite(a.duration) && a.duration) || seconds);
      showPlay(`Playing ${sample.label} through the speakers, ${secs()} s`, 0);
      a.ontimeupdate = () => { if (player === a && a.duration) setPlay(Math.min(100, Math.round((a.currentTime / a.duration) * 100))); };
      a.onended = () => {
        URL.revokeObjectURL(url);
        control.classList.remove("done");
        if (player !== a) return;
        player = null;
        showPlay(`Played ${sample.label}, ${secs()} s. With listening on, the ring should have moved.`, 100);
        playTimer = setTimeout(hidePlay, 3000);
      };
      a.onerror = () => { if (player === a) failPlay(control, "Could not play the sample. Check the sound output and try again."); };
      control.classList.add("done");
      await a.play();
      if (player === a) playStatus.textContent = `Playing ${sample.label} through the speakers, ${secs()} s`;
    } catch (err) {
      const blocked = err && (err.name === "NotAllowedError" || err.name === "AbortError");
      failPlay(control, blocked ? "The browser blocked the sound. Tap Play again; if it stays silent, check that the phone is not muted." : "Could not play the sample. Check the sound output and try again.");
    }
  }

  function stopAloud() {
    if (player) { player.pause(); player = null; }
    clearTimeout(playTimer);
    hidePlay();
  }
  function showPlay(text, pct) {
    if (!playBox) return;
    if (playError) playError.hidden = true;
    playBox.hidden = false;
    playStatus.textContent = text;
    setPlay(pct);
  }
  function setPlay(pct) {
    if (!playProgress) return;
    playProgress.setAttribute("aria-valuenow", String(pct));
    fill(playFill, pct);
  }
  function hidePlay() {
    if (!playBox) return;
    playBox.hidden = true;
    if (playFill) { if (G) G.killTweensOf(playFill); playFill.style.transform = "scaleX(0)"; }
  }
  function failPlay(control, text) {
    control.classList.remove("done");
    player = null;
    hidePlay();
    if (playError) { playError.textContent = text; playError.hidden = false; }
    else note.textContent = text;
  }

  // Through the app: decode, resample to 16 kHz, loop, then one frame per second.
  async function sendToApp(sample) {
    cancelRun();
    const mine = { cancelled: false, timer: null };
    run = mine;
    showRun(`Loading ${sample.label}…`, 0);
    fold();
    let frames;
    try {
      frames = await prepare(sample);
    } catch (err) {
      showRun("Could not decode the sample in this browser.", 0);
      run = null;
      return;
    }
    if (mine.cancelled) return;
    const feed = window.btFeed;
    if (!feed) { showRun("The app did not load completely; reload the page.", 0); run = null; return; }
    feed.begin();
    if (!feed.open()) {
      showRun("Connecting to the analysis server…", 0);
      const opened = await waitFor(() => feed.open() || mine.cancelled, OPEN_WAIT_MS);
      if (mine.cancelled) return;
      if (!opened) { showRun("Could not connect to the analysis server. Is it running?", 0); feed.end("Could not connect for the sample."); run = null; return; }
    }
    const total = frames.length;
    const quiet = QUIET_AFTER[sample.kind] || 2;
    let i = 0;
    const step = () => {
      if (mine.cancelled) return;
      if (i >= total) {
        showRun(sample.kind === "cry" ? "Sent. The cry has ended; the question about it appears when the server closes the episode." : "Sent. The app should have stayed on No.", 100, "Sent");
        mine.timer = setTimeout(() => { if (run === mine) { run = null; hideRun(); feed.end(); unfold(); } }, 2500);
        return;
      }
      feed.push(frames[i]);
      i += 1;
      const sounding = i <= LOOP_S;
      showRun(sounding ? `Sending ${sample.label}: second ${i} of ${LOOP_S}` : `Quiet after the sound: ${i - LOOP_S} of ${quiet} s`, Math.round((i / total) * 100),
        sounding ? `${sample.label}: ${i} of ${LOOP_S} s` : `Quiet: ${i - LOOP_S} of ${quiet} s`);
      mine.timer = setTimeout(step, 1000);
    };
    step();
  }

  async function prepare(sample) {
    const res = await fetch(sample.url, { headers });
    if (!res.ok) throw new Error(String(res.status));
    const bytes = await res.arrayBuffer();
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    let decoded;
    try {
      decoded = await new Promise((resolve, reject) => {
        const p = ctx.decodeAudioData(bytes, resolve, reject);
        if (p && p.then) p.then(resolve, reject);
      });
    } finally {
      ctx.close().catch(() => {});
    }
    let data = decoded.getChannelData(0);
    if (decoded.numberOfChannels > 1) {                          // mono: average the channels
      const mixed = new Float32Array(data.length);
      for (let c = 0; c < decoded.numberOfChannels; c++) {
        const ch = decoded.getChannelData(c);
        for (let i = 0; i < mixed.length; i++) mixed[i] += ch[i] / decoded.numberOfChannels;
      }
      data = mixed;
    }
    if (decoded.sampleRate !== RATE) data = typeof resample === "function" ? resample(data, decoded.sampleRate, RATE) : linear(data, decoded.sampleRate, RATE);
    const sound = new Float32Array(RATE * LOOP_S);
    for (let i = 0; i < sound.length; i++) sound[i] = data[i % data.length];
    const quiet = QUIET_AFTER[sample.kind] || 2;
    const frames = [];
    for (let s = 0; s < LOOP_S; s++) frames.push(sound.subarray(s * RATE, (s + 1) * RATE));
    for (let s = 0; s < quiet; s++) frames.push(new Float32Array(RATE));   // digital silence: well under -50 dBFS
    return frames;
  }

  function linear(samples, from, to) {
    const ratio = from / to;
    const out = new Float32Array(Math.floor(samples.length / ratio));
    for (let i = 0; i < out.length; i++) {
      const pos = i * ratio, lo = Math.floor(pos), hi = Math.min(lo + 1, samples.length - 1);
      out[i] = samples[lo] + (samples[hi] - samples[lo]) * (pos - lo);
    }
    return out;
  }

  function waitFor(test, ms) {
    return new Promise((resolve) => {
      const started = Date.now();
      const tick = () => {
        if (test()) return resolve(true);
        if (Date.now() - started > ms) return resolve(false);
        setTimeout(tick, 200);
      };
      tick();
    });
  }

  function fill(node, pct) {
    if (!node) return;
    if (G && !reduced) G.to(node, { scaleX: pct / 100, duration: 0.3, ease: "power2.out", overwrite: "auto" });
    else node.style.transform = `scaleX(${pct / 100})`;
  }

  function showRun(text, pct, short) {
    runBox.hidden = false;
    runStatus.textContent = text;
    progress.setAttribute("aria-valuenow", String(pct));
    fill(progressFill, pct);
    if (dockText) dockText.textContent = short || text;
    if (dockProgress) dockProgress.setAttribute("aria-valuenow", String(pct));
    fill(dockFill, pct);
    syncBar();
  }

  function hideRun() {
    runBox.hidden = true;
    if (progressFill) { if (G) G.killTweensOf(progressFill); progressFill.style.transform = "scaleX(0)"; }
    if (dockFill) { if (G) G.killTweensOf(dockFill); dockFill.style.transform = "scaleX(0)"; }
    syncBar();
  }

  // The bar shows while a sample is sent on a phone and the samples sheet is not open.
  function syncBar() {
    if (!dockBar || !dock) return;
    const samplesOpen = window.nav && window.nav.sheet() === "sheet-samples";
    const show = !!run && phone() && !samplesOpen;
    dockBar.hidden = !show;
    dock.classList.toggle("sampling", show);
    document.body.classList.toggle("sampling", show);
  }

  // On phones the sheet closes when a sample starts so the dials can be watched; it comes back when
  // the run ends by itself, unless another sheet (the question) has taken its place.
  function fold() {
    folded = false;
    if (!phone() || !window.nav || window.nav.sheet() !== "sheet-samples") return;
    folded = true;
    window.nav.closeSheet();
    if (window.nav.current() !== "live") window.nav.go("live");
    const hero = el("hero");
    if (hero) hero.scrollIntoView({ block: "start", behavior: reduced ? "auto" : "smooth" });
    syncBar();
  }
  function unfold() {
    const again = folded;
    folded = false;
    if (again && window.nav && !window.nav.sheet()) window.nav.openSheet("sheet-samples");
  }

  function cancelRun() {
    if (!run) return;
    run.cancelled = true;
    clearTimeout(run.timer);
    run = null;
    folded = false;
    hideRun();
  }

  const stopRun = () => {
    const feed = window.btFeed;
    cancelRun();
    if (feed) feed.end("Sample stopped. Press Start to listen with the microphone.");
  };
  stopButton.addEventListener("click", stopRun);
  if (dockStop) dockStop.addEventListener("click", stopRun);
  if (dockOpen) dockOpen.addEventListener("click", () => { if (window.nav) window.nav.openSheet("sheet-samples"); });
  document.addEventListener("bt:sheet", syncBar);
  laptop.addEventListener("change", syncBar);
  // Stop in the header, or anything else that stops listening, ends the run too; Start with the
  // microphone takes over the connection from the sample.
  document.addEventListener("bt:stopped", cancelRun);
  const start = el("start");
  if (start) start.addEventListener("click", () => { if (run && window.btFeed) { cancelRun(); window.btFeed.end(); } });

  load();
})();
