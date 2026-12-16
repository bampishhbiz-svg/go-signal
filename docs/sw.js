const CACHE = "signal-v12";
const SHELL = ["./", "index.html", "manifest.json", "icon-192.png", "lwc.js"];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL))));
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
// Data: cuba network dulu, kalau offline guna cache
self.addEventListener("fetch", e => {
  e.respondWith(fetch(e.request).then(r => {
    const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); return r;
  }).catch(() => caches.match(e.request)));
});
