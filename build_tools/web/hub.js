/* The front door of the app online. It keeps the app's files on the phone, so that the app opens at once and without internet,
   brings a new version beside the running one, and shows how to put it on an iPhone's Home Screen.
   files.json (made by build_site.py) names every file with a fingerprint: what did not change is not loaded again. */
"use strict";
(() => {
  const BASE = new URL(".", document.baseURI).pathname, $ = id => document.getElementById(id), pause = s => new Promise(r => setTimeout(r, s * 1000));
  const agent = navigator.userAgent, iphone = /iPhone|iPad|iPod/i.test(agent) || navigator.maxTouchPoints > 1 && /Mac/.test(navigator.platform), android = /Android/i.test(agent);
  const home = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches, chromium = /Google Inc/.test(navigator.vendor || "");
  const TYPES = { js: "text/javascript", mjs: "text/javascript", wasm: "application/wasm", json: "application/json", html: "text/html; charset=utf-8", png: "image/png", jpg: "image/jpeg", webp: "image/webp", m4a: "audio/mp4", ttf: "font/ttf", otf: "font/otf", woff2: "font/woff2", zip: "application/zip", gz: "application/gzip" };
  const type = path => TYPES[path.split(".").pop()] || "application/octet-stream";
  const mine = files => files.filter(f => !f.for || f.for === (chromium ? "chromium" : "others"));
  const door = name => { for (const id of ["wait", "iphone", "android"]) $(id).hidden = id !== name; };
  const say = (words, part = null, more = "") => { $("words").textContent = words; $("bar").classList.toggle("busy", part === null); if (part !== null) $("bar").firstElementChild.style.width = Math.round(part * 100) + "%"; $("more").hidden = !more; $("more").textContent = more; };
  const mb = n => (n / 1e6).toFixed(1), print = async data => [...new Uint8Array(await crypto.subtle.digest("SHA-256", data))].map(b => b.toString(16).padStart(2, "0")).join("").slice(0, 16);

  /* ---- the files */
  async function kept(cache, name) { const r = await cache.match(BASE + name); return r ? r.json() : null; }
  const keep = (cache, name, value) => cache.put(BASE + name, new Response(JSON.stringify(value), { headers: { "Content-Type": "application/json" } }));
  async function newest() { const r = await fetch("files.json?now=" + Date.now(), { cache: "no-store" }); if (!r.ok) throw new Error("files " + r.status); return r.json(); }

  async function bring(cache, list, told, all_of_them = !told) {
    /* every file that is not here yet, three at a time; told: only what the app needs to open */
    const want = [], here = new Set((await cache.keys()).map(r => new URL(r.url).pathname));
    for (const f of mine(list.files)) if ((all_of_them || !f.later) && !here.has(BASE + "f/" + f.id) && !want.some(w => w.id === f.id)) want.push(f);
    const small = "DecompressionStream" in window, all = want.reduce((n, f) => n + (small && f.gz || f.size), 0); let got = 0;
    const one = async f => {
      for (let tries = 0; ; tries++) {
        let mine = 0;
        try {
          const zipped = small && f.gz, r = await fetch(f.path + (zipped ? ".gz" : "") + "?now=" + f.id, { cache: "no-cache" });  // ("now=": from the website, not from sw.js)
          if (!r.ok) throw new Error(f.path + " " + r.status);
          let flow = r.body.pipeThrough(new TransformStream({ transform(part, to) { mine += part.byteLength; got += part.byteLength; told && told(got, all); to.enqueue(part); } }));
          if (zipped) flow = flow.pipeThrough(new DecompressionStream("gzip"));
          const data = await new Response(flow).arrayBuffer();
          if (await print(data) !== f.id) throw new Error(f.path + " is not complete");
          await cache.put(BASE + "f/" + f.id, new Response(data, { headers: { "Content-Type": type(f.path), "Content-Length": String(f.size) } }));
          return;
        } catch (e) {
          got -= mine;
          if (tries > 2) throw e;
          await pause(1 + tries * 2);
        }
      }
    };
    want.sort((a, b) => b.size - a.size);
    await Promise.all([0, 1, 2].map(async () => { while (want.length) await one(want.shift()); }));
  }

  async function stock() {
    /* Without a keeper (a private window, for example) the app comes straight from the website every time. */
    let cache, refused = null;
    try {
      cache = await caches.open("hub"); if (!crypto.subtle) throw new Error("no fingerprints");
      navigator.serviceWorker.addEventListener("controllerchange", () => {});
    } catch (e) { return console.warn("no keeper:", String(e && e.message || e)); }
    const keeper = navigator.serviceWorker.register("sw.js", { scope: BASE }).catch(e => { refused = e; });
    await Promise.race([keeper, pause(1.5)]);  // a refusal comes at once; a slow phone gets its time, and loads meanwhile
    if (refused) return console.warn("no keeper:", String(refused.message || refused));
    const next = await kept(cache, "next");
    if (next) { await keep(cache, "current", next); await cache.delete(BASE + "next"); }
    if (!next && !await kept(cache, "current")) {
      const list = await newest();
      await bring(cache, list, (got, all) => say(`Loading ${mb(got)} of ${mb(all)} MB`, got / all, "Only this first time. After that the app also opens without internet."));
      await keep(cache, "current", list);
      navigator.storage && navigator.storage.persist && navigator.storage.persist().catch(() => {});
    }
    setTimeout(() => refresh(cache).catch(() => {}), 9000);  // what can come later, and a newer version: that one is there the next time
    const worker = await Promise.race([keeper, pause(15)]);
    if (worker && !navigator.serviceWorker.controller) await Promise.race([new Promise(r => navigator.serviceWorker.addEventListener("controllerchange", r, { once: true })), pause(8)]);
    (navigator.serviceWorker.controller || worker && worker.active || { postMessage() {} }).postMessage("again");
  }
  async function refresh(cache) {
    while (!shown) await pause(2);
    const now = await kept(cache, "current");
    if (!now) return;
    await bring(cache, now);
    const list = await newest();
    if (list.version !== now.version) { await bring(cache, list); await keep(cache, "next", list); }
    const good = new Set([...now.files, ...list.files].map(f => BASE + "f/" + f.id));
    for (const r of await cache.keys()) { const p = new URL(r.url).pathname; if (p.startsWith(BASE + "f/") && !good.has(p)) await cache.delete(r); }
  }

  /* The display engine puts its own page setting in place of ours. With that one Safari zooms into a field that is tapped,
     and stays there: everything after it is cut off on the right. Upright, the app has the whole screen of an iPhone, with the
     line at its bottom; lying on its side, Safari keeps the page away from the camera. */
  const lying = () => screen.orientation && /^landscape/.test(screen.orientation.type || "");
  const size = () => { const want = "width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" + (lying() ? "" : ", viewport-fit=cover"); for (const m of document.querySelectorAll('meta[name="viewport"]')) if (m.content !== want) m.content = want; };
  new MutationObserver(size).observe(document.head, { childList: true });

  /* The app asks for the room of that line, and hears it again when it changes (in_browser.py) */
  const edge = document.createElement("i"); edge.style.cssText = "position:fixed;left:0;bottom:0;width:0;height:env(safe-area-inset-bottom,0px);visibility:hidden;pointer-events:none";
  document.body.append(edge); let told = -1;
  const channel = "BroadcastChannel" in window ? new BroadcastChannel("hub") : null, tell = again => { const now = edge.offsetHeight; if (channel && (again || now !== told)) channel.postMessage(told = now); };
  if (channel) channel.onmessage = e => { if (e.data === "?") tell(true); };
  addEventListener("resize", () => { size(); setTimeout(tell, 300); }); document.addEventListener("visibilitychange", () => setTimeout(tell, 500));
  for (const s of [1, 3, 8, 20]) setTimeout(tell, s * 1000);

  /* ---- the way to the Home Screen, in the words of this browser */
  function steps() {
    const safari = +(/Version\/(\d+)/.exec(agent) || [])[1] || 0, corner = /CriOS|FxiOS|EdgiOS/.test(agent) || !/iPhone|iPod/i.test(agent), inside = !/Safari\//.test(agent);
    const put = (id, title, words) => { $(id).querySelector("b").textContent = title; $(id).querySelector("span").textContent = words; };
    if (corner) put("share", "Tap the Share sign", "At the top right, next to the address.");
    else if (safari >= 26) put("share", "Tap the three dots, then Share", "The dots are at the bottom right. If you see the Share sign itself, tap that.");
    else if (safari) put("share", "Tap the Share sign", "At the bottom of Safari, in the middle.");
    if (inside) { $("inside").hidden = false; $("taps").textContent = "This window belongs to another app, so first open the page in Safari."; }
  }

  /* ---- the app */
  const script = src => new Promise((ok, no) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = () => no(new Error(src)); document.head.append(s); });
  let shown = false;
  function open() { if (shown) return; shown = true; $("door").classList.add("gone"); setTimeout(() => $("door").remove(), 600); /*READ*/ }
  function sorry(what) {
    console.error(what); door("wait"); $("bar").hidden = true; $("again").hidden = false; $("again").onclick = () => location.reload();
    const old = !("DecompressionStream" in window);
    say(navigator.onLine === false ? "No internet just now" : old ? "This phone's software is too old" : "The app could not open", 0,
      navigator.onLine === false ? "The first time the app needs internet. After that it opens without." : old ? "An iPhone needs iOS 16.4 or newer: look in Settings, General, Software Update." : String(what && what.message || what).slice(0, 160));
  }
  window.flet = { pyodide: true, multiView: false, noCdn: true, webSocketEndpoint: "/ws", entrypointBaseUrl: BASE, assetBase: BASE, routeUrlStrategy: "hash", canvasKitBaseUrl: BASE + "canvaskit/", pyodideUrl: BASE + "pyodide/pyodide.mjs",
    webRenderer: "canvaskit", fontFallbackBaseUrl: null, appPackageUrl: "app.tar.gz", micropipIncludePre: false, pythonModuleName: "main" };  // (what Flet's own start page says)
  flet.flutterAppLoaded = new Promise(r => { flet.flutterAppResolve = r; });
  async function start() {
    door("wait");
    try {
      await stock().catch(e => { if (e && e.name === "QuotaExceededError") console.warn("no room to keep the app"); else throw e; });
      say("Opening...");
      const Plain = window.Worker;
      window.Worker = class extends Plain { constructor(...a) { super(...a); this.addEventListener("message", e => { if (e.data === "hub:ready") open(); }); } };
      await script("python.js");
      const connect = globalThis.jsConnect;
      globalThis.jsConnect = async (...a) => { try { await connect(...a); } catch (e) { sorry(e); throw e; } setTimeout(open, 20000); };
      await script("flutter_bootstrap.js");
      setTimeout(() => { if (!shown && $("words")) say("Still opening...", null, "An older phone needs a moment the first time."); }, 15000);
    } catch (e) { sorry(e); }
  }

  /* Safari can bring the page back frozen: then the app begins anew */
  addEventListener("pageshow", e => { if (e.persisted && navigator.vendor && navigator.vendor.startsWith("Apple")) location.reload(); });
  let looked = null; try { looked = sessionStorage.getItem("hub.look"); } catch (e) { /* asks again */ }
  const go = () => { try { sessionStorage.setItem("hub.look", "1"); } catch (e) { /* asks again */ } start(); };
  if (home || looked || !iphone && !android) start();
  else { if (iphone) steps(); door(iphone ? "iphone" : "android"); $(iphone ? "look" : "here").onclick = go; newest().then(l => { const n = mine(l.files).filter(f => !f.later).reduce((s, f) => s + (f.gz || f.size), 0); if ($("size")) $("size").textContent = Math.round(n / 1e6) + " MB"; }).catch(() => {}); }
})();
