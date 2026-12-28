// Browser client: microphone -> 1 s windows at 16 kHz -> WebSocket -> live cards.
const TARGET_RATE = 16000;
const HISTORY = 30;

const el = (id) => document.getElementById(id);
const ui = {
  start: el("start"), stop: el("stop"), status: el("status"),
  crying: el("crying"), cryHint: el("cry-hint"), cardCry: el("card-cry"),
  need: el("need"), needHint: el("need-hint"),
  mood: el("mood"), stress: el("stress"), stressBar: el("stress-bar"),
  level: el("level"), pitch: el("pitch"), dist: el("dist"),
  chart: el("chart"), contextKnown: el("context-known"),
  feedback: el("feedback"), feedbackStatus: el("feedback-status"), learning: el("learning"),
  announce: el("announce"), explain: el("explain"),
};
let lastAnnounced = null;
const CONTEXT_FIELDS = ["age_months", "hours_since_feed", "hours_awake", "hours_since_diaper"];
let feedbackCount = 0;
let feedbackEpisode = null;   // set by features.js: the episode the answer is about

let audioContext, stream, socket, workletNode;
let firstResult = false;
const history = [];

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
    window.history.replaceState(null, "", location.pathname + location.search);   // `history` is the chart buffer here
    const token = decodeURIComponent(m[1]);
    try { localStorage.setItem(TOKEN_KEY, token); } catch (err) { /* private mode: this visit only */ }
    return token;
  }
  try { return localStorage.getItem(TOKEN_KEY) || null; } catch (err) { return null; }
}

function forgetToken() {
  try { localStorage.removeItem(TOKEN_KEY); } catch (err) { /* nothing stored */ }
}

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

async function start() {
  ui.start.disabled = true;
  if (ui.explain) ui.explain.hidden = true;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    setStatus("The microphone only works on a secure page. Open the app over https, or on this computer as localhost.");
    ui.start.disabled = false;
    return;
  }
  setStatus("Asking for the microphone…");
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
  } catch (err) {
    setStatus(err && err.name === "NotFoundError" ? "No microphone was found. Plug one in, then press Start again." : "Microphone access was refused. Allow it in the browser's site settings, then press Start again.");
    ui.start.disabled = false;
    return;
  }
  audioContext = new AudioContext({ sampleRate: TARGET_RATE });
  await audioContext.audioWorklet.addModule("worklet.js");
  const source = audioContext.createMediaStreamSource(stream);
  workletNode = new AudioWorkletNode(audioContext, "window-collector");
  source.connect(workletNode);

  workletNode.port.onmessage = (event) => {
    const samples = event.data;
    if (!socket || socket.readyState !== WebSocket.OPEN) return;
    const resampled = audioContext.sampleRate === TARGET_RATE ? samples : resample(samples, audioContext.sampleRate, TARGET_RATE);
    socket.send(resampled.buffer);
  };
  ui.stop.disabled = false;
  if (await checkHealth()) connect();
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
    if (h.detector_error) setStatus(h.detector_error);
    else if (h.detector_ready === false) setStatus("Connected. The cry model is still loading, first results in a moment…");
  } catch (err) {
    setStatus("Could not reach the analysis server. Is it running? Retrying…");
  }
  return true;
}

function connect() {
  if (!stream) return;
  setStatus(everConnected ? "Reconnecting…" : "Connecting to the analysis server…");
  socket = new WebSocket(WS_URL, TOKEN ? ["bt", "bt-token." + base64url(TOKEN)] : ["bt"]);
  socket.binaryType = "arraybuffer";
  firstResult = false;
  socket.onopen = () => {
    reconnectDelay = 1000;
    everConnected = true;
    setStatus("Connected. Loading the model, the first result takes a moment…");
    sendContext();
  };
  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    document.dispatchEvent(new CustomEvent("bt:message", { detail: data }));   // features.js listens
    if (data.episodes && !data.feedback) return;                                // rendered by features.js
    if (data.error) {
      setStatus(data.message || data.error);
      return;
    }
    if (data.feedback) {
      feedbackCount = data.count || feedbackCount;
      if (data.learning) ui.learning.textContent = learningText(data.learning);
      ui.feedbackStatus.textContent = data.feedback === "saved" ? `Saved. ${feedbackCount} confirmation${feedbackCount === 1 ? "" : "s"} so far.`
        : data.feedback === "too_soon" ? "One confirmation every few seconds, please." : "Not saved.";
      return;
    }
    if (!firstResult) { firstResult = true; setStatus("Listening. Keep the phone within a few metres of your baby."); }
    render(data);
  };
  socket.onclose = (event) => {
    socket = null;
    if (!stream) return;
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
  setStatus(everConnected ? `Connection lost. Reconnecting in ${seconds} s…` : `Cannot reach the analysis server. Check that it is running; retrying in ${seconds} s…`);
  reconnectTimer = setTimeout(() => { reconnectTimer = null; if (stream) connect(); }, reconnectDelay);
  reconnectDelay = Math.min(reconnectDelay * 2, 30000);
}

function stop(message = "Microphone off. Press Start to begin.") {
  if (reconnectTimer) clearTimeout(reconnectTimer);
  reconnectTimer = null;
  reconnectDelay = 1000;
  everConnected = false;
  firstResult = false;
  if (socket) socket.onclose = null;
  if (workletNode) workletNode.disconnect();
  if (stream) stream.getTracks().forEach((t) => t.stop());
  if (audioContext) audioContext.close();
  const s = socket;
  stream = audioContext = socket = workletNode = null;
  if (s) s.close();
  ui.stop.disabled = true;
  ui.start.disabled = false;
  setStatus(message);
  document.dispatchEvent(new CustomEvent("bt:stopped"));   // features.js clears "Crying now"
}

function resample(samples, from, to) {
  const ratio = from / to;
  const out = new Float32Array(Math.floor(samples.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const pos = i * ratio;
    const lo = Math.floor(pos);
    const hi = Math.min(lo + 1, samples.length - 1);
    out[i] = samples[lo] + (samples[hi] - samples[lo]) * (pos - lo);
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
  ui.stress.textContent = a.stress;
  ui.stressBar.style.width = `${a.stress}%`;
  ui.level.textContent = `${a.level_db} dBFS`;
  ui.pitch.textContent = a.f0_hz ? `${a.f0_hz} Hz` : "—";
  ui.dist.textContent = Object.keys(a.need_dist).length
    ? Object.entries(a.need_dist).sort((x, y) => y[1] - x[1]).map(([k, v]) => `${label(k)} ${Math.round(v * 100)}%`).join(" · ")
    : "—";
  history.push({ cry: a.cry_prob, stress: a.stress / 100 });
  if (history.length > HISTORY) history.shift();
  drawChart();
}

function drawChart() {
  const ctx = ui.chart.getContext("2d");
  const { width, height } = ui.chart;
  ctx.clearRect(0, 0, width, height);
  const theme = getComputedStyle(document.documentElement);   // follows light and dark mode
  const colour = (name) => theme.getPropertyValue(name).trim();
  ctx.strokeStyle = colour("--line");
  ctx.beginPath(); ctx.moveTo(0, height / 2); ctx.lineTo(width, height / 2); ctx.stroke();
  const step = width / (HISTORY - 1);
  const line = (key, colour) => {
    ctx.strokeStyle = colour; ctx.lineWidth = 2; ctx.beginPath();
    history.forEach((p, i) => {
      const x = width - (history.length - 1 - i) * step;
      const y = height - 4 - p[key] * (height - 8);
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.stroke();
  };
  line("cry", colour("--cry"));
  line("stress", colour("--stress"));
}

// Plain words for the Crying card: a quiet room is not "No, 0% confident".
function cryText(a) {
  const pct = Math.round(a.cry_prob * 100);
  if (a.crying) return `${pct}% likely a cry`;
  if (a.level_db < -50) return "Quiet, nothing to judge";
  return `Sound, but not a cry (${pct}%)`;
}

function learningText(l) {
  if (!l || l.confirmations === undefined) return "";
  if (l.personal) return `Learnt from your ${l.confirmations} confirmations`;
  return `Still learning your baby: ${l.confirmations} of ${l.needed} confirmations`;
}

function label(key) {
  if (key === "lonely") return "Wants company";
  return key ? key.charAt(0).toUpperCase() + key.slice(1) : "—";
}

function setStatus(text) { ui.status.textContent = text; }
