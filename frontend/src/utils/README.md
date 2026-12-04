# Utilities Module (`frontend/src/utils/`)

Pure helper functions for date sorting, badge image fallbacks, knockout tie notes, model eligibility checks, and localStorage data-version cache invalidation.

> [!NOTE]
> **Related Documentation & Runbooks:**
> - **Frontend Hub:** [`frontend/README.md`](../../README.md) · [`frontend/src/services/README.md`](../services/README.md)
> - **Key Entry Points:** [`dateFormatters.js`](dateFormatters.js) · [`imageFallbacks.js`](imageFallbacks.js) · [`knockout.js`](knockout.js) · [`matchModel.js`](matchModel.js) · [`router.js`](router.js) · [`staticData.js`](staticData.js) · [`teamProfileCache.js`](teamProfileCache.js)

## Business Rules & Invariants
- **URL Routing (`router.js`):** `parseUrlRoute`, `navigateTo`, and `updateUrlRoute` synchronize `?tab=...&matchId=...&playerId=...&team=...&p1=...&p2=...` with browser history (`popstate`) and legacy `#match-` hashes.
- **Model Prediction Eligibility (`matchModel.js`):** `hasModelPrediction` checks competition model support and match validity so cup/unsupported fixtures skip prediction fetches cleanly. `probabilityToOdds` turns a model probability in percent into its decimal odds equivalent (`100 / p`), shown next to every model percentage.
- **Versioned Cache (`teamProfileCache.js`):** Caches team profile slices (`getCachedTeamData`, `setCachedTeamData`, `calculateTeamExpiry`, `clearTeamCache`, `clearAllCaches`) and polls `/api/data-version` via `syncDataVersion` (`cache: 'no-store'`) to flush both localStorage and in-memory `apiCache` after rebuilds/refreshes.
- **Image Fallback Handling (`imageFallbacks.js`):** `handleImageFallback` and `handleTeamBadgeError` swap broken CDN/local image URLs to local fallback SVG assets cleanly without infinite `onerror` loops.
- **Static Demo Mode (`staticData.js`):** with `VITE_STATIC_DATA=1` (GitHub Pages build) `installStaticApi` replaces `window.fetch` for `/api/*` so every GET reads a JSON file exported by `scripts/ops/build_static_site.py` (`staticPath` must match `static_file` there, pinned by `tests/test_static_site.py`); writes and `/api/admin/*` answer 405, a missing file answers 404, and absolute `/badges/` and `/competitions/` paths in payloads and source get the `VITE_BASE_PATH` prefix.
- **Change rule:** Keep utility functions pure and framework-agnostic; re-verify with `npm run lint && npm run build`.
