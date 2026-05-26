// Service Worker - Chunk Loading and Cache Management
const CACHE_NAME = 'rover-v3.3.1';
const STATIC_CACHE = 'rover-static-v3.3.1';

// Static assets to cache
const STATIC_ASSETS = [
  '/',
  '/manifest.json',
  '/rover-logo.png',
  '/vertex-logo.png',
  '/cortex-logo.png',
  '/ally-logo.png'
];

// Install event
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then((cache) => cache.addAll(STATIC_ASSETS))
      .then(() => self.skipWaiting())
  );
});

// Activate event
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cacheName) => {
          if (cacheName !== CACHE_NAME && cacheName !== STATIC_CACHE) {
            return caches.delete(cacheName);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

// Fetch event - Chunk loading error handling
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // Block Cloudflare Insights and other tracking scripts
  if (url.hostname.includes('cloudflareinsights.com') ||
    url.pathname.includes('beacon.min.js') ||
    url.hostname.includes('google-analytics.com') ||
    url.hostname.includes('googletagmanager.com')) {
    event.respondWith(new Response('', { status: 204 }));
    return;
  }

  // CRITICAL: Don't intercept external favicon/image requests
  if (url.origin !== self.location.origin) {
    return; // Let browser handle external requests directly
  }

  // Special handling for Next.js chunk files
  if (url.pathname.includes('/_next/static/chunks/')) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          // Cache successful response
          if (response.ok) {
            const responseClone = response.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(request, responseClone);
            });
          }
          return response;
        })
        .catch(() => {
          // Return from cache on network error
          return caches.match(request).then((cachedResponse) => {
            if (cachedResponse) {
              return cachedResponse;
            }
            // If not in cache either, redirect to home page
            return caches.match('/');
          });
        })
    );
    return;
  }

  // Font preload optimization
  if (url.pathname.includes('/_next/static/media/') && url.pathname.includes('.woff2')) {
    event.respondWith(
      caches.match(request).then((response) => {
        if (response) {
          return response;
        }
        return fetch(request).then((response) => {
          if (response.ok) {
            const responseClone = response.clone();
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(request, responseClone);
            });
          }
          return response;
        });
      })
    );
    return;
  }

  // Favicon requests - bypass SW completely, let browser handle
  if (url.pathname.includes('/favicon') || url.pathname.endsWith('.ico')) {
    return; // Don't intercept, let browser fetch directly
  }

  // API requests - NEVER intercept, always go to network directly
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/api')) {
    return; // Let browser handle API calls directly
  }

  // Navigation requests (HTML pages) - NEVER intercept, always go to server
  if (request.mode === 'navigate') {
    return; // Let browser handle page navigation directly
  }

  // Normal cache strategy for static assets only (images, CSS, JS not covered above)
  if (request.method === 'GET') {
    event.respondWith(
      caches.match(request)
        .then((response) => {
          if (response) {
            return response;
          }
          return fetch(request).then((response) => {
            if (response.ok && url.origin === location.origin) {
              const responseClone = response.clone();
              caches.open(CACHE_NAME).then((cache) => {
                cache.put(request, responseClone);
              });
            }
            return response;
          });
        })
    );
  }
});

// Message handling
self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }

  if (event.data && event.data.type === 'CLEAR_CACHE') {
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cacheName) => caches.delete(cacheName))
      );
    }).then(() => {
      event.ports[0].postMessage({ success: true });
    });
  }
});
