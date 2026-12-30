/* Dragobrat Snow & 3D Map — Offline-First Service Worker (v8.0) */
const SW_VERSION = '__SW_VERSION__';
const SHELL = `shell-${SW_VERSION}`;
const PAGES = 'pages-v1';
const IMAGES = 'img-v1';
const TILES = 'tiles-v1';
const KEEP_CACHES = new Set([SHELL, PAGES, IMAGES, TILES]);

const SHELL_LIST = [
  './',
  './index.html',
  './manifest.json',
  './icon.svg',
  './icons/icon-180.png',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-512-maskable.png',
  './vendor/maplibre-gl-4.7.1.js',
  './vendor/maplibre-gl-4.7.1.css',
  './vendor/chart-4.4.7.umd.min.js',
  './fonts/fonts.css',
  './fonts/inter-400-cyrillic.woff2',
  './fonts/inter-400-latin.woff2',
  './fonts/inter-500-cyrillic.woff2',
  './fonts/inter-500-latin.woff2',
  './fonts/inter-600-cyrillic.woff2',
  './fonts/inter-600-latin.woff2',
  './fonts/inter-tight-600-cyrillic.woff2',
  './fonts/inter-tight-600-latin.woff2',
  './fonts/inter-tight-700-cyrillic.woff2',
  './fonts/inter-tight-700-latin.woff2',
  './mountain/dem_256.png',
  './mountain/sat_1024.jpg',
  './mountain/sim_now.png',
  './mountain/zones_mask.png',
];

const TILE_HOSTS = [
  'server.arcgisonline.com',
  'tile.opentopomap.org',
  's3.amazonaws.com',
];

async function trimCache(cacheName, maxEntries) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  if (keys.length <= maxEntries) return;
  const toDelete = keys.slice(0, keys.length - maxEntries);
  await Promise.all(toDelete.map((k) => cache.delete(k)));
}

function fetchWithTimeout(req, timeoutMs) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('timeout')), timeoutMs);
    fetch(req)
      .then((res) => {
        clearTimeout(timer);
        resolve(res);
      })
      .catch((err) => {
        clearTimeout(timer);
        reject(err);
      });
  });
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL)
      .then((cache) => cache.addAll(SHELL_LIST))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => !KEEP_CACHES.has(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  const sameOrigin = url.origin === self.location.origin;

  // 1. Navigation: network-first with 4s timeout (mountain cellular hangs!) -> cached page
  if (req.mode === 'navigate') {
    event.respondWith((async () => {
      const pageCache = await caches.open(PAGES);
      const netPromise = fetch(req).then((res) => {
        if (res && res.ok) {
          pageCache.put('./index.html', res.clone());
        }
        return res;
      });
      try {
        const res = await Promise.race([
          netPromise,
          new Promise((_, rej) => setTimeout(() => rej(new Error('nav-timeout')), 4000)),
        ]);
        if (res && res.ok) return res;
      } catch (_) {
        // Keep netPromise alive in background so cache refreshes if slow response arrives
        event.waitUntil(netPromise.catch(() => {}));
      }
      const cached =
        (await pageCache.match('./index.html')) ||
        (await caches.match('./index.html')) ||
        (await caches.match('./'));
      if (cached) return cached;
      return new Response('Offline — open once with internet to cache Dragobrat data.', {
        status: 503,
        headers: { 'Content-Type': 'text/plain; charset=utf-8' },
      });
    })());
    return;
  }

  // 2. Map tiles (Esri / OpenTopoMap / AWS Terrarium): cache-first with 300-tile FIFO cap & 204 offline fallback
  if (TILE_HOSTS.some((h) => url.hostname.endsWith(h))) {
    event.respondWith((async () => {
      const cache = await caches.open(TILES);
      const hit = await cache.match(req);
      if (hit) return hit;
      try {
        const res = await fetch(req);
        if (res && (res.ok || res.type === 'opaque')) {
          cache.put(req, res.clone()).then(() => trimCache(TILES, 300));
          return res;
        }
      } catch (_) {}
      return new Response(null, { status: 204 });
    })());
    return;
  }

  if (!sameOrigin) return;

  const path = url.pathname;

  // 3. Static shell assets (vendor, fonts, icons, mountain, manifest): cache-first
  if (
    path.includes('/vendor/') ||
    path.includes('/fonts/') ||
    path.includes('/icons/') ||
    path.includes('/mountain/') ||
    path.endsWith('/manifest.json') ||
    path.endsWith('/icon.svg')
  ) {
    event.respondWith((async () => {
      const hit = await caches.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res && res.ok) {
        const shell = await caches.open(SHELL);
        shell.put(req, res.clone());
      }
      return res;
    })());
    return;
  }

  // 4. Live webcams (fixed filenames): network-first with 3s timeout -> IMAGES fallback
  if (path.includes('/cams/')) {
    event.respondWith((async () => {
      const cache = await caches.open(IMAGES);
      try {
        const res = await fetchWithTimeout(req, 3000);
        if (res && res.ok) {
          cache.put(req, res.clone()).then(() => trimCache(IMAGES, 400));
          return res;
        }
      } catch (_) {}
      const hit = await cache.match(req);
      return hit || new Response(null, { status: 504 });
    })());
    return;
  }

  // 5. Immutable timelapse & news thumbnails: cache-first + FIFO 400 cap
  if (path.includes('/timelapse/') || path.includes('/news/')) {
    event.respondWith((async () => {
      const cache = await caches.open(IMAGES);
      const hit = await cache.match(req);
      if (hit) return hit;
      try {
        const res = await fetch(req);
        if (res && res.ok) {
          cache.put(req, res.clone()).then(() => trimCache(IMAGES, 400));
          return res;
        }
      } catch (_) {}
      return new Response(null, { status: 504 });
    })());
    return;
  }

  // 6. Data JSON endpoints: network-first -> PAGES fallback
  if (path.includes('/data/')) {
    event.respondWith((async () => {
      const cache = await caches.open(PAGES);
      try {
        const res = await fetchWithTimeout(req, 3500);
        if (res && res.ok) {
          cache.put(req, res.clone());
          return res;
        }
      } catch (_) {}
      const hit = await cache.match(req);
      return hit || new Response('{}', { status: 503, headers: { 'Content-Type': 'application/json' } });
    })());
  }
});
