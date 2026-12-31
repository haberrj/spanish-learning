const pages = ["offline.html", "offline.js"].map(
  (x) => new URL(x, self.registration.scope).href,
);
self.addEventListener("install", (e) =>
  e.waitUntil(caches.open("rumbo-offline-v1").then((c) => c.addAll(pages))),
);
self.addEventListener("fetch", (e) => {
  if (e.request.method === "GET" && pages.includes(e.request.url))
    e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
