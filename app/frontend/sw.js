// Service worker: keeps the app shell (page, scripts, styles, icons) so the installed app opens
// without the network. Nothing else is cached: /api, /ws, the certificate and every non-GET
// request go straight to the server, and audio never passes through fetch at all (it travels on
// the WebSocket). Shell files are fetched network-first so an updated server is seen at once;
// the cache is the fallback when the server is unreachable.
const CACHE = "bt-shell-v4";
const SHELL = ["./", "index.html", "app.js", "dashboard.js", "features.js", "samples.js", "nav.js", "worklet.js",
  "style.css", "layout.css", "favicon.svg",
  "vendor/gsap.min.js", "vendor/chart.umd.js", "fonts/atkinson-400.ttf", "fonts/atkinson-700.ttf",
  "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png",
  "icons/apple-touch-icon.png"];
// Shell files added by the round-3 charts and polish work: cached one by one, so a file that is not
// on the server yet does not fail the whole install (SHELL above is all-or-nothing).
const EXTRA = ["tokens.css", "charts.css", "charts.js", "motion.js", "icons.svg", "baby.js"];
const NEVER = ["/api/", "/ws", "/baby-translator.crt"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) =>
    cache.addAll(SHELL.map((p) => new Request(p, { cache: "reload" })))
      .then(() => Promise.all(EXTRA.map((p) => cache.add(new Request(p, { cache: "reload" })).catch(() => null))))
  ).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (NEVER.some((p) => url.pathname.startsWith(p))) return;
  const name = url.pathname.replace(/^\/+/, "");
  const inShell = req.mode === "navigate" || SHELL.includes(name) || EXTRA.includes(name);
  if (!inShell) return;
  event.respondWith(
    fetch(req).then((res) => {
      if (res.ok && res.type === "basic") caches.open(CACHE).then((cache) => cache.put(req.mode === "navigate" ? "./" : req, res.clone()));
      return res;
    }).catch(() => caches.match(req.mode === "navigate" ? "./" : req).then((hit) => hit || Response.error()))
  );
});
