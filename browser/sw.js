// Offline copy of the site. Each file must match the hash fixed when the site was built, so
// a page never mixes files of two versions.
const CACHE = "b3-ir-__VERSION__";
const FILES = __FILES__;
const scope = new URL(self.registration.scope);
const at = (path) => new URL(path, scope).href;

self.addEventListener("install", (event) => event.waitUntil((async () => {
  const cache = await caches.open(CACHE);
  await cache.addAll(Object.entries(FILES).map(([path, integrity]) => new Request(at(path), { integrity, cache: "no-cache" })));
})()));

// Sent by a page that has not loaded anything yet (runtime.mjs), so it can start over.
self.addEventListener("message", (event) => { if (event.data === "activate") self.skipWaiting(); });

self.addEventListener("activate", (event) => event.waitUntil((async () => {
  for (const key of await caches.keys()) if (key.startsWith("b3-ir-") && key !== CACHE) await caches.delete(key);
})()));

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  const path = url.pathname.slice(scope.pathname.length) || "index.html";
  if (!Object.hasOwn(FILES, path)) return;
  event.respondWith(caches.open(CACHE).then((c) => c.match(at(path))).then((hit) => hit || fetch(event.request)));
});
