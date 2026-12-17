/*
 * Opens Tizm without internet and shows notifications. `FILES` is written above by
 * vite.config.ts: every file of this release. Data is never kept here, see
 * src/offline/memory.ts.
 */
const CACHE = 'tizm';
// The same page for every address but one: at the own address of a centre `/` is its
// public page, see backend/apps/site.
const PAGE = '/login';
const PATIENCE = 5000;

self.addEventListener('install', (event) => {
  event.waitUntil(saveFiles());
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(removeOldFiles());
  self.clients.claim();
});

/** Their names change with the content: what is saved already is good. */
async function saveFiles() {
  const cache = await caches.open(CACHE);
  const saved = new Set((await cache.keys()).map(({ url }) => new URL(url).pathname));
  await cache.addAll(FILES.filter((file) => !saved.has(file)));
  await cache.add(new Request(PAGE, { cache: 'reload' }));
}

async function removeOldFiles() {
  const cache = await caches.open(CACHE);
  for (const request of await cache.keys()) {
    const { pathname } = new URL(request.url);
    if (pathname !== PAGE && !FILES.includes(pathname)) await cache.delete(request);
  }
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const { origin, pathname } = new URL(request.url);
  if (request.method !== 'GET' || origin !== self.location.origin) return;
  if (pathname.startsWith('/assets/')) event.respondWith(savedFile(request));
  else if (pathname.startsWith('/api/v1/logos/')) event.respondWith(savedFile(request, true));
  else if (request.mode === 'navigate' && !/^\/(api|admin|c|mcp|oauth|\.well-known)(\/|$)/.test(pathname))
    event.respondWith(page(event));
});

async function savedFile(request, isNew = false) {
  const cache = await caches.open(CACHE);
  // A page and this file ask for it with different headers, the file is the same.
  const saved = await cache.match(request, { ignoreVary: true });
  if (saved) return saved;
  const response = await fetch(request);
  if (isNew && response.ok) await cache.put(request, response.clone());
  return response;
}

/** The newest one, and the saved one if the internet is off or too slow. */
async function page(event) {
  const cache = await caches.open(CACHE);
  try {
    const response = await fetch(event.request, { signal: AbortSignal.timeout(PATIENCE) });
    if (response.status >= 500) throw new Error('The server is down');
    const isOurs = new URL(event.request.url).pathname !== '/';
    if (response.ok && isOurs) event.waitUntil(cache.put(PAGE, response.clone()));
    return response;
  } catch {
    return (await cache.match(PAGE, { ignoreVary: true })) ?? Response.error();
  }
}

self.addEventListener('push', (event) => {
  const { title, text, url, tag } = event.data.json();
  event.waitUntil(
    self.registration.showNotification(title, {
      body: text,
      tag,
      icon: '/icon-192.png',
      badge: '/badge.png',
      data: { url },
    }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil(show(event.notification.data.url));
});

async function show(url) {
  const [open] = await self.clients.matchAll({ type: 'window' });
  if (!open) return self.clients.openWindow(url);
  await open.focus();
  return open.navigate(url);
}
