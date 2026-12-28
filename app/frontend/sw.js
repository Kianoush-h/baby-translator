// Service worker: keeps the app shell (page, scripts, styles, icons) so the installed app opens
// without the network. Nothing else is cached: /api, /ws, the certificate and every non-GET
// request go straight to the server, and audio never passes through fetch at all (it travels on
// the WebSocket). Shell files are fetched network-first so an updated server is seen at once;
// the cache is the fallback when the server is unreachable.
const CACHE = "bt-shell-v2";
const SHELL = ["./", "index.html", "app.js", "dashboard.js", "features.js", "samples.js", "worklet.js", "style.css", "favicon.svg",
  "vendor/gsap.min.js", "fonts/atkinson-400.ttf", "fonts/atkinson-700.ttf",
  "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png",
  "icons/apple-touch-icon.png"];
const NEVER = ["/api/", "/ws", "/baby-translator.crt"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL.map((p) => new Request(p, { cache: "reload" })))).then(() => self.skipWaiting()));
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
  const inShell = req.mode === "navigate" || SHELL.includes(url.pathname.replace(/^\/+/, ""));
  if (!inShell) return;
  event.respondWith(
    fetch(req).then((res) => {
      if (res.ok && res.type === "basic") caches.open(CACHE).then((cache) => cache.put(req.mode === "navigate" ? "./" : req, res.clone()));
      return res;
    }).catch(() => caches.match(req.mode === "navigate" ? "./" : req).then((hit) => hit || Response.error()))
  );
});
