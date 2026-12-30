/* The keeper of the app online: it hands out the files that hub.js has put on the phone. What is not there comes from the internet. */
"use strict";
const BASE = new URL(".", self.location).pathname, FONTS = "https://fonts.gstatic.com";
let names = null;
addEventListener("install", () => self.skipWaiting());
addEventListener("activate", e => e.waitUntil(self.clients.claim()));
addEventListener("message", e => { if (e.data === "again") names = null; });
async function known(cache) {
  if (!names) { const r = await cache.match(BASE + "current"); names = r ? new Map((await r.json()).files.map(f => [f.path, f.id])) : null; }
  return names || new Map();
}
/* Safari asks for sounds piece by piece, and wants exactly the piece */
async function piece(answer, wish) {
  const m = /^bytes=(\d*)-(\d*)$/.exec(wish || "");
  if (!m) return answer;
  const all = await answer.arrayBuffer(), n = all.byteLength, from = m[1] ? +m[1] : Math.max(0, n - +m[2]), to = m[1] && m[2] ? Math.min(+m[2], n - 1) : n - 1;
  if (from > to) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${n}` } });
  return new Response(all.slice(from, to + 1), { status: 206, headers: { "Content-Type": answer.headers.get("Content-Type"), "Content-Range": `bytes ${from}-${to}/${n}`, "Content-Length": String(to - from + 1), "Accept-Ranges": "bytes" } });
}
async function file(request, url) {
  const cache = await caches.open("hub"), all = await known(cache), path = request.mode === "navigate" ? "index.html" : decodeURIComponent(url.pathname.slice(BASE.length)) || "index.html";
  const got = all.has(path) && await cache.match(BASE + "f/" + all.get(path));
  return got ? piece(got, request.headers.get("range")) : fetch(request);
}
async function font(request) {
  const cache = await caches.open("hub-fonts"), had = await cache.match(request);
  if (had) return had;
  const got = await fetch(request); if (got.ok) cache.put(request, got.clone()); return got;
}
addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET") return;
  if (url.origin === FONTS) return e.respondWith(font(e.request));
  if (url.origin !== self.location.origin || !url.pathname.startsWith(BASE) || url.search.includes("now=") || url.pathname.endsWith(".gz") && !url.pathname.endsWith("app.tar.gz") || url.pathname === BASE + "sw.js") return;
  e.respondWith(file(e.request, url));
});
