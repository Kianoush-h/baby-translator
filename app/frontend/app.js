// Browser client: microphone -> 1 s windows at 16 kHz -> WebSocket -> live indicators.
// The gauges, meters and charts are drawn by dashboard.js (window.dash); this file owns the
// microphone, the socket, the text values and the connection states.
const TARGET_RATE = 16000;
const QUIET_DB = -50;          // under this a window is "quiet" (the same line the Crying card uses)
const QUIET_AFTER_S = 20;      // this long without sound: send every 2 s instead of every 1 s
const SLOW_WINDOWS = 2;        // seconds per frame when quiet or in the background (the server smooths over seconds)

const el = (id) => document.getElementById(id);
const ui = {
  start: el("start"), stop: el("stop"), status: el("status"),
  crying: el("crying"), cryHint: el("cry-hint"), cardCry: el("card-cry"),
  need: el("need"), needHint: el("need-hint"),
  mood: el("mood"), stress: el("stress"),
  level: el("level"), pitch: el("pitch"), dist: el("dist"), rate: el("rate"),
  contextKnown: el("context-known"),
  feedback: el("feedback"), feedbackStatus: el("feedback-status"), learning: el("learning"),
  announce: el("announce"), explain: el("explain"),
  keepAwake: el("keep_awake"), wakeStatus: el("wake-status"), tokenLine: el("token-line"), forgetToken: el("forget-token"),
};
let lastAnnounced = null;
const CONTEXT_FIELDS = ["age_months", "hours_since_feed", "hours_awake", "hours_since_diaper"];
let feedbackCount = 0;
let feedbackEpisode = null;   // set by features.js: the episode the answer is about

let audioContext, stream, socket, workletNode, fallbackNode;
let firstResult = false;
let sampleFeed = false;       // a test sound (samples.js) is being pushed through the frame path

ui.start.addEventListener("click", start);
ui.stop.addEventListener("click", () => stop());
for (const id of [...CONTEXT_FIELDS, "asleep", "teething_or_vaccine"]) {
  el(id).addEventListener("change", sendContext);
}
ui.feedback.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => sendFeedback(b.dataset.answer)));

function readContext() {
  const ctx = {};
  for (const id of CONTEXT_FIELDS) {
    const v = el(id).value;
    ctx[id] = v === "" ? null : Number(v);
  }
  if (el("asleep").checked) ctx.hours_awake = 0;
  ctx.teething_or_vaccine = el("teething_or_vaccine").checked;
  return ctx;
}

function sendContext() {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send("context " + JSON.stringify(readContext()));
}

function sendFeedback(answer) {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  socket.send("feedback " + answer + (feedbackEpisode ? " " + feedbackEpisode : ""));
  ui.feedbackStatus.textContent = "Saving…";
}

// Connection: the socket reconnects by itself with backoff while the microphone is on.
// An access token (BT_TOKEN on the server) arrives once in the URL fragment, /#token=..., and is
// removed from the address bar so it never reaches history or server logs. It is remembered in this
// browser's localStorage so that the app added to the home screen, which starts from ./ without a
// fragment, can still connect; "Forget the access token" in the Phone section clears it.
const TOKEN_KEY = "bt.token";
const TOKEN = readToken();
const WS_URL = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;
const AUTH_HEADERS = TOKEN ? { Authorization: `Bearer ${TOKEN}` } : {};

function readToken() {
  const m = /(?:^#|&)token=([^&]+)/.exec(location.hash);
  if (m) {
    window.history.replaceState(null, "", location.pathname + location.search);
    const token = decodeURIComponent(m[1]);
    try { localStorage.setItem(TOKEN_KEY, token); } catch (err) { /* private mode: this visit only */ }
    return token;
  }
  try { return localStorage.getItem(TOKEN_KEY) || null; } catch (err) { return null; }
}

function forgetToken() {
  try { localStorage.removeItem(TOKEN_KEY); } catch (err) { /* nothing stored */ }
  ui.tokenLine.hidden = true;
  setStatus("Access token forgotten. Open the page again with the link that contains #token=… to connect.", "off");
}
if (TOKEN) ui.tokenLine.hidden = false;
ui.forgetToken.addEventListener("click", forgetToken);

// Installable app: the service worker keeps the page, scripts and icons so the home-screen app opens
// without the network; it never touches /api, /ws or audio (sw.js). The page works without it.
if ("serviceWorker" in navigator && window.isSecureContext) {
  window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => { /* the page works without it */ }));
}

function base64url(text) {
  return btoa(String.fromCharCode(...new TextEncoder().encode(text))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
let reconnectTimer = null;
let reconnectDelay = 1000;
let everConnected = false;

// Phone browsers: the microphone needs a secure page; iOS Safari may ignore the 16 kHz request or
// refuse it (then the default rate is used and the client resamples), starts the AudioContext
// suspended until a user gesture (resumed inside the Start tap and on the next tap after an
// interruption), and ends the microphone track when the screen locks or a call comes in.
async function start() {
  ui.start.disabled = true;
  if (ui.explain) ui.explain.hidden = true;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    setStatus(window.isSecureContext
      ? "This browser cannot open the microphone. Use Safari on iPhone or Chrome on Android."
      : "The microphone only works on a secure page. Open the app over https, or on this computer as localhost.", "error");
    ui.start.disabled = false;
    return;
  }
  setStatus("Asking for the microphone…", "asking");
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
  } catch (err) {
    setStatus(microphoneError(err), "error");
    ui.start.disabled = false;
    return;
  }
  ui.start.disabled = true;                // a sample run stopped by this press re-enabled it meanwhile
  try {
    await openAudio(!IOS);                 // iOS: the hardware rate, resampled here; others: ask for 16 kHz
  } catch (err) {
    stop("The browser could not start audio processing (" + (err && err.name ? err.name : "error") + "). Reload the page and press Start again.");
    return;
  }
  stream.getAudioTracks().forEach((t) => { t.onended = onTrackEnded; });
  audioContext.onstatechange = onContextState;
  ui.stop.disabled = false;
  sender.reset();
  requestWakeLock();
  if (socket && socket.readyState <= WebSocket.OPEN) return;   // a sample run already opened the socket
  if (await checkHealth()) connect();
}

function microphoneError(err) {
  const name = err && err.name;
  if (name === "NotFoundError" || name === "DevicesNotFoundError") return "No microphone was found. Plug one in, then press Start again.";
  if (name === "NotReadableError" || name === "AbortError") return "The microphone is busy or unavailable; another app may be using it. Close that app, then press Start again.";
  if (name === "SecurityError") return "The microphone only works on a secure page. Open the app over https, or on this computer as localhost.";
  return "Microphone access was refused. Allow it in the browser's site settings (iPhone: Settings, Safari, Microphone; Android: the lock icon by the address, Permissions), then press Start again.";
}

const IOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

// Opens the context and the capture node. A context at 16 kHz is tried first where the browser
// honours it; if the browser refuses the rate, or refuses to connect the microphone to it (Safari
// wants the hardware rate), the default rate is used and resample() brings it to 16 kHz.
async function openAudio(askForRate) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  let ctx = null;
  try {
    ctx = askForRate ? new Ctx({ sampleRate: TARGET_RATE }) : new Ctx();
    if (ctx.state !== "running") await ctx.resume();   // still inside the tap on iOS
    await attachCapture(ctx, stream);
  } catch (err) {
    if (ctx) ctx.close().catch(() => {});
    if (!askForRate) throw err;
    workletNode = fallbackNode = null;
    return openAudio(false);
  }
  audioContext = ctx;
}

// AudioWorklet where it exists (Chrome, Safari 14.5 and later); ScriptProcessorNode otherwise.
async function attachCapture(ctx, mediaStream) {
  const source = ctx.createMediaStreamSource(mediaStream);
  if (ctx.audioWorklet && typeof AudioWorkletNode !== "undefined") {
    await ctx.audioWorklet.addModule("worklet.js");
    workletNode = new AudioWorkletNode(ctx, "window-collector");
    workletNode.port.onmessage = (event) => onWindow(event.data);
    source.connect(workletNode);
    return;
  }
  const size = ctx.sampleRate;
  let buffer = new Float32Array(size);
  let filled = 0;
  fallbackNode = ctx.createScriptProcessor(4096, 1, 1);
  fallbackNode.onaudioprocess = (event) => {
    const input = event.inputBuffer.getChannelData(0);
    let offset = 0;
    while (offset < input.length) {
      const take = Math.min(input.length - offset, size - filled);
      buffer.set(input.subarray(offset, offset + take), filled);
      filled += take;
      offset += take;
      if (filled === size) { onWindow(buffer); buffer = new Float32Array(size); filled = 0; }
    }
  };
  source.connect(fallbackNode);
  fallbackNode.connect(ctx.destination);   // Safari runs a ScriptProcessor only when it reaches the output; it carries silence
}

function onWindow(samples) {
  if (!socket || socket.readyState !== WebSocket.OPEN) return;
  if (sampleFeed) return;                  // a test sound is being sent: the room's frames would dilute it
  const resampled = audioContext.sampleRate === TARGET_RATE ? samples : resample(samples, audioContext.sampleRate, TARGET_RATE);
  sender.push(resampled);
}

// Battery and data: frames are Int16 (half the bytes of Float32), and when the page is in the
// background or nothing has been heard for QUIET_AFTER_S seconds two windows go out as one 2 s
// frame, so the radio wakes half as often. The first sound heard goes out at once.
const sender = {
  pending: [], quietSince: null, bytes: 0,
  reset() { this.pending = []; this.quietSince = null; this.bytes = 0; showRate(); },
  // How many 1 s windows make one frame right now, and why.
  mode() {
    if (document.visibilityState === "hidden") return { n: SLOW_WINDOWS, why: "page in the background" };
    if (this.quietSince !== null && Date.now() - this.quietSince >= QUIET_AFTER_S * 1000) return { n: SLOW_WINDOWS, why: "quiet for a while" };
    return { n: 1, why: "" };
  },
  push(samples) {
    const loud = levelDb(samples) >= QUIET_DB;
    if (loud) this.quietSince = null;
    else if (this.quietSince === null) this.quietSince = Date.now();
    this.pending.push(samples);
    if (loud || this.pending.length >= this.mode().n) this.flush();
    showRate();
  },
  flush() {
    if (!this.pending.length || !socket || socket.readyState !== WebSocket.OPEN) { this.pending = []; return; }
    const total = this.pending.reduce((n, s) => n + s.length, 0);
    const frame = new Int16Array(total);
    let at = 0;
    for (const s of this.pending) {
      for (let i = 0; i < s.length; i++) {
        const v = s[i];
        frame[at++] = v >= 1 ? 32767 : v <= -1 ? -32768 : (v * 32767) | 0;
      }
    }
    this.pending = [];
    this.bytes += frame.byteLength;
    socket.send(frame.buffer);
  },
};

function levelDb(samples) {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  return samples.length ? 10 * Math.log10(sum / samples.length + 1e-12) : -120;
}

function showRate() {
  if (!stream && !sampleFeed) { ui.rate.textContent = "—"; return; }
  const { n, why } = sender.mode();
  ui.rate.textContent = `every ${n} s${why ? ` (${why})` : ""}, 16-bit, ${Math.round(TARGET_RATE * 2 / 1024 / n)} kB/s`;
}

function onTrackEnded() {
  if (!stream) return;
  stop("The phone took the microphone away (screen lock, a call or another app). Press Start to listen again.");
}

function onContextState() {
  if (!audioContext || !stream) return;
  if (audioContext.state === "running") { if (firstResult) setStatus("Listening. Keep the phone within a few metres of your baby.", "listening"); return; }
  setStatus("Audio paused by the phone (" + audioContext.state + "). Tap anywhere to resume.", "error", "Paused");
}

async function resumeIfSuspended() {
  if (!audioContext || !stream || audioContext.state === "running") return;
  try { await audioContext.resume(); } catch (err) { /* needs another gesture */ }
}
document.addEventListener("touchend", resumeIfSuspended, { passive: true });
document.addEventListener("click", resumeIfSuspended);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") { resumeIfSuspended(); requestWakeLock(); }
  if (stream) showRate();
});

// Keep the screen on: Screen Wake Lock API, behind a toggle, only while listening. Not every browser
// has it (iOS Safari 16.4 and later, Chrome on Android); without it the status says so.
const PHONE_KEY = "bt.phone";
let wakeLock = null;
const phone = Object.assign({ keepAwake: false }, readPhoneSettings());
ui.keepAwake.checked = phone.keepAwake;
ui.keepAwake.addEventListener("change", () => {
  phone.keepAwake = ui.keepAwake.checked;
  try { localStorage.setItem(PHONE_KEY, JSON.stringify(phone)); } catch (err) { /* keep in memory */ }
  if (phone.keepAwake) requestWakeLock(); else releaseWakeLock();
  showWakeStatus();
});
if (!("wakeLock" in navigator)) ui.keepAwake.disabled = true;
showWakeStatus();

function readPhoneSettings() {
  try { return JSON.parse(localStorage.getItem(PHONE_KEY) || "{}") || {}; } catch (err) { return {}; }
}

async function requestWakeLock() {
  if (!phone.keepAwake || !stream || !("wakeLock" in navigator) || document.visibilityState !== "visible") return;
  if (wakeLock && !wakeLock.released) return;
  try {
    wakeLock = await navigator.wakeLock.request("screen");
    wakeLock.addEventListener("release", showWakeStatus);
  } catch (err) {
    wakeLock = null;                         // low battery mode or a browser setting refused it
  }
  showWakeStatus();
}

function releaseWakeLock() {
  if (wakeLock) { wakeLock.release().catch(() => {}); wakeLock = null; }
  showWakeStatus();
}

function showWakeStatus() {
  if (!("wakeLock" in navigator)) { ui.wakeStatus.textContent = "Not available in this browser. The screen locks after the phone's usual time and listening stops; raise the auto-lock time in the phone's settings instead."; return; }
  if (!phone.keepAwake) { ui.wakeStatus.textContent = "Off. The phone locks its screen after its usual time; listening stops when it does."; return; }
  if (wakeLock && !wakeLock.released) { ui.wakeStatus.textContent = "On. The screen stays on while listening; it uses more battery, so keep the phone plugged in overnight."; return; }
  ui.wakeStatus.textContent = stream ? "On, but the phone refused it (low power mode?). The screen may still lock." : "On. Takes effect when listening starts.";
}

// Returns false when the server refuses this page (no or wrong token, other origin): the
// browser only sees a failed handshake for that, so it is asked over HTTP first.
async function checkHealth() {
  try {
    const access = await fetch("/api/access", { headers: AUTH_HEADERS });
    if (access.status === 401) {
      stop(TOKEN ? "The access token is wrong. Open the page again with the link that contains #token=…" : "This server needs an access token. Open the page as http://<server>/#token=… with the token it was started with.");
      return false;
    }
    if (access.status === 403) {
      stop("The server does not allow this page's address. Open it from the server's own address.");
      return false;
    }
    const h = await (await fetch("/api/health", { headers: AUTH_HEADERS })).json();
    if (h.detector_error) setStatus(h.detector_error, "error");
    else if (h.detector_ready === false) setStatus("Connected. The cry model is still loading, first results in a moment…", "connecting");
  } catch (err) {
    setStatus("Could not reach the analysis server. Is it running? Retrying…", "reconnecting");
  }
  return true;
}

function connect() {
  if (!stream && !sampleFeed) return;
  setStatus(everConnected ? "Reconnecting…" : "Connecting to the analysis server…", everConnected ? "reconnecting" : "connecting");
  socket = new WebSocket(WS_URL, TOKEN ? ["bt", "bt-token." + base64url(TOKEN)] : ["bt"]);
  socket.binaryType = "arraybuffer";
  firstResult = false;
  socket.onopen = () => {
    reconnectDelay = 1000;
    everConnected = true;
    setStatus("Connected. Loading the model, the first result takes a moment…", "connecting");
    socket.send("format int16");
    sendContext();
  };
  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    document.dispatchEvent(new CustomEvent("bt:message", { detail: data }));   // features.js listens
    if (data.episodes && !data.feedback) return;                                // rendered by features.js
    if (data.error) {
      setStatus(data.message || data.error, "error");
      return;
    }
    if (data.feedback) {
      feedbackCount = data.count || feedbackCount;
      if (data.learning) ui.learning.textContent = learningText(data.learning);
      ui.feedbackStatus.textContent = data.feedback === "saved" ? `Saved. ${feedbackCount} confirmation${feedbackCount === 1 ? "" : "s"} so far.`
        : data.feedback === "too_soon" ? "One confirmation every few seconds, please." : "Not saved.";
      return;
    }
    if (!firstResult) { firstResult = true; setStatus(stream ? "Listening. Keep the phone within a few metres of your baby." : "Listening to the sample, not the microphone.", "listening"); }
    render(data);
  };
  socket.onclose = (event) => {
    socket = null;
    if (!stream && !sampleFeed) return;
    if (event.code === 1008) {
      stop(`The server refused this connection (${event.reason || "not allowed"}). Open the page from the server's own address${TOKEN ? "" : ", with #token=… if one is set"}.`);
      return;
    }
    scheduleReconnect();
  };
  socket.onerror = () => { /* onclose follows and schedules the retry */ };
}

function scheduleReconnect() {
  const seconds = Math.round(reconnectDelay / 1000);
  setStatus(everConnected ? `Connection lost. Reconnecting in ${seconds} s…` : `Cannot reach the analysis server. Check that it is running; retrying in ${seconds} s…`, "reconnecting");
  reconnectTimer = setTimeout(() => { reconnectTimer = null; if (stream || sampleFeed) connect(); }, reconnectDelay);
  reconnectDelay = Math.min(reconnectDelay * 2, 30000);
}

function stop(message = "Microphone off. Press Start to begin.", state = message === "Microphone off. Press Start to begin." ? "off" : "error") {
  sampleFeed = false;
  if (reconnectTimer) clearTimeout(reconnectTimer);
  reconnectTimer = null;
  reconnectDelay = 1000;
  everConnected = false;
  firstResult = false;
  if (socket) socket.onclose = null;
  if (workletNode) workletNode.disconnect();
  if (fallbackNode) { fallbackNode.onaudioprocess = null; fallbackNode.disconnect(); }
  if (stream) stream.getTracks().forEach((t) => { t.onended = null; t.stop(); });
  if (audioContext) { audioContext.onstatechange = null; audioContext.close().catch(() => {}); }
  const s = socket;
  stream = audioContext = socket = workletNode = fallbackNode = null;
  if (s) s.close();
  releaseWakeLock();
  showRate();
  ui.stop.disabled = true;
  ui.start.disabled = false;
  setStatus(message, state);
  if (window.dash) dash.stopped();
  document.dispatchEvent(new CustomEvent("bt:stopped"));   // features.js clears "Crying now"; samples.js ends a run
}

// Test sounds (samples.js): frames made from a sample file travel the microphone's path, sender ->
// socket, so the indicators, the episodes and the confirmation panel react without a microphone.
// begin() opens the connection when the microphone has not; end() closes it again unless it has.
const feed = {
  begin() {
    sampleFeed = true;
    ui.stop.disabled = false;
    showRate();
    if (socket || reconnectTimer) return;
    checkHealth().then((ok) => { if (ok && sampleFeed && !socket) connect(); });
  },
  open() { return !!socket && socket.readyState === WebSocket.OPEN; },
  push(samples) { sender.push(samples); sender.flush(); },   // the microphone's frames are held back meanwhile (onWindow)
  end(message = "Sample finished. Press Start to listen with the microphone.") {
    if (!sampleFeed) return;
    sampleFeed = false;
    if (!stream) stop(message, "off");
    else showRate();
  },
};
window.btFeed = feed;

// Rate conversion for browsers that do not give 16 kHz: a box average over `ratio` samples takes
// out most of what would alias, then linear interpolation picks the output samples.
function resample(samples, from, to) {
  const ratio = from / to;
  const box = Math.max(1, Math.round(ratio));
  let src = samples;
  if (box > 1) {
    src = new Float32Array(samples.length);
    let acc = 0;
    for (let i = 0; i < samples.length; i++) {
      acc += samples[i];
      if (i >= box) acc -= samples[i - box];
      src[i] = acc / Math.min(i + 1, box);
    }
  }
  const out = new Float32Array(Math.floor(samples.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const pos = i * ratio;
    const lo = Math.floor(pos);
    const hi = Math.min(lo + 1, src.length - 1);
    out[i] = src[lo] + (src[hi] - src[lo]) * (pos - lo);
  }
  return out;
}

function render(a) {
  ui.crying.textContent = a.crying ? "Yes" : "No";
  ui.cryHint.textContent = cryText(a);
  if (a.crying !== lastAnnounced) {      // screen readers hear the Crying card only when it changes
    lastAnnounced = a.crying;
    ui.announce.textContent = a.crying ? `Crying. Mood ${label(a.mood)}, intensity ${a.stress}.` : "Not crying now.";
  }
  ui.cardCry.classList.toggle("active", a.crying);
  if (a.crying && a.need) {
    ui.need.textContent = label(a.need);
    ui.needHint.textContent = `${Math.round(a.need_conf * 100)}% sure, from the sound and what you entered`;
  } else if (a.crying) {
    ui.need.textContent = "Not sure yet";
    ui.needHint.textContent = "No reason stands out in this cry";
  } else {
    ui.need.textContent = "—";
    ui.needHint.textContent = "Shown while a cry is heard";
  }
  ui.contextKnown.textContent = (a.context_known || []).join(" · ");
  ui.learning.textContent = learningText(a.learning);
  ui.mood.textContent = label(a.mood);
  if (!window.dash) ui.stress.textContent = a.stress;          // dashboard.js counts the number up otherwise
  ui.level.textContent = `${a.level_db} dBFS`;
  ui.pitch.textContent = a.f0_hz ? `${a.f0_hz} Hz` : "—";
  ui.dist.textContent = Object.keys(a.need_dist).length
    ? Object.entries(a.need_dist).sort((x, y) => y[1] - x[1]).map(([k, v]) => `${label(k)} ${Math.round(v * 100)}%`).join(" · ")
    : "—";
  if (window.dash) dash.update(a);                              // ring, arc, mood scale, bars, meter and chart
}

// Plain words for the Crying card: a quiet room is not "No, 0% confident".
function cryText(a) {
  const pct = Math.round(a.cry_prob * 100);
  if (a.crying) return `${pct}% likely a cry`;
  if (a.level_db < QUIET_DB) return "Quiet, nothing to judge";
  return `Sound, but not a cry (${pct}%)`;
}

// The expectation comes from the server's learning dict (research/personal-model.md):
// balanced accuracy measured on test babies, its band across babies and chance.
function learningText(l) {
  if (!l || l.confirmations === undefined) return "";
  const e = l.expected;
  const pct = (v) => `${Math.round(v * 100)} percent`;
  if (l.personal) {
    const expect = e ? ` Expect about ${pct(e.accuracy)} right (${pct(e.chance)} by chance; ${pct(e.low)} to ${pct(e.high)} across test babies).` : "";
    return `Learnt from your ${l.confirmations} confirmations.${expect}`;
  }
  const after = e ? ` After ${l.needed}, expect about ${pct(e.accuracy)} right (${pct(e.chance)} by chance).` : "";
  return `Learning your baby: ${l.confirmations} of ${l.needed} confirmations.${after}`;
}

function label(key) {
  if (key === "lonely") return "Wants company";
  return key ? key.charAt(0).toUpperCase() + key.slice(1) : "—";
}

// The sentence goes to the status line; the state (off, asking, connecting, listening,
// reconnecting, error) colours the pill in the header, with an optional word for it.
function setStatus(text, state, word) {
  ui.status.textContent = text;
  if (state && window.dash) dash.status(state, word);
}
