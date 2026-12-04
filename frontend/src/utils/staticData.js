// Static demo mode (VITE_STATIC_DATA=1, GitHub Pages): every GET to /api/* is answered by a JSON file
// that scripts/ops/build_static_site.py wrote from the real API, and writes are not available.
// staticPath must stay in step with `static_file` in that script (tests/test_static_site.py).

export const STATIC_DATA = import.meta.env.VITE_STATIC_DATA === '1';

const BASE = import.meta.env.BASE_URL;
const UNSAFE = /[^A-Za-z0-9._-]/g;
const UNSAFE_PATH = /[^A-Za-z0-9._/-]/g;
const ABSOLUTE_ASSET = /(["'])\/(badges|competitions)\//g;
const UNAVAILABLE_ACTION = 'Bu işlem demo sürümünde kullanılamıyor.';

/** `/api/a/b?y=2&x=1` -> `api/a/b/x_1_y_2.json`; no query -> `api/a/b/index.json`. */
export function staticPath(url) {
  const [rawPath, rawQuery = ''] = url.split('?', 2);
  const path = decodeURIComponent(rawPath).replace(/^\/+|\/+$/g, '').replace(UNSAFE_PATH, '_');
  const params = new URLSearchParams(rawQuery);
  for (const [key, value] of [...params]) {
    // Premier League is the default competition and a refresh flag never changes the stored answer.
    if (value === '' || key === 'force_recalc' || (key === 'competition' && value === 'premier_league')) {
      params.delete(key);
    }
  }
  params.sort();
  const query = params.toString();
  const name = query ? query.replace(/[=&]/g, '_').replace(UNSAFE, '_') : 'index';
  return `${path}/${name}.json`;
}

function jsonResponse(body, status) {
  return new Response(body, { status, headers: { 'Content-Type': 'application/json' } });
}

async function staticFetch(realFetch, input, init) {
  const method = (init?.method || 'GET').toUpperCase();
  if (method !== 'GET' || input.startsWith('/api/admin/')) {
    return jsonResponse(JSON.stringify({ detail: UNAVAILABLE_ACTION }), 405);
  }
  // "no-cache" revalidates by ETag on each call, so a re-exported file shows up at once.
  const response = await realFetch(`${BASE}${staticPath(input)}`, { signal: init?.signal, cache: 'no-cache' });
  if (!response.ok) {
    return jsonResponse(JSON.stringify({ detail: 'Bu veri demo sürümünde yok.' }), 404);
  }
  // Badge and logo paths inside the payloads are absolute; Pages serves the site below a sub-path.
  const text = (await response.text()).replace(ABSOLUTE_ASSET, `$1${BASE}$2/`);
  return jsonResponse(text, 200);
}

/** Route every `/api/*` fetch of the app to the exported files. Call once before the first render. */
export function installStaticApi() {
  if (!STATIC_DATA) return;
  const realFetch = window.fetch.bind(window);
  window.fetch = (input, init) => (
    typeof input === 'string' && input.startsWith('/api/')
      ? staticFetch(realFetch, input, init)
      : realFetch(input, init)
  );
}
