# API Module

FastAPI service layer exposing fixtures, standings, team/player/referee profiles, league statistics, live match predictions, model audit metrics, and token-protected admin sync endpoints.

> [!NOTE]
> **Related Documentation & Runbooks:**
> - **Contracts & Frontend Parity:** [`docs/model_api_integration.md`](../../docs/model_api_integration.md) · [`frontend/src/services/README.md`](../../frontend/src/services/README.md) · [`scripts/check_api_endpoints.py`](../../scripts/check_api_endpoints.py)
> - **Key Entry Points:** [`server.py`](server.py) · [`etag.py`](etag.py) · [`match_refresh.py`](match_refresh.py) · [`state.py`](state.py) · [`prediction_service.py`](prediction_service.py) · [`league_prediction.py`](league_prediction.py) · [`security.py`](security.py) · [`routes/predict.py`](routes/predict.py) · [`routes/meta.py`](routes/meta.py) · [`routes/fixtures.py`](routes/fixtures.py) · [`routes/matches.py`](routes/matches.py) · [`routes/teams.py`](routes/teams.py) · [`routes/players.py`](routes/players.py) · [`routes/stats.py`](routes/stats.py)

## Business Rules & Invariants
- **HTTP Transport (`server.py`, `etag.py`):** `GZipMiddleware` compresses responses `>= 1024` bytes; `ETagMiddleware` adds blake2b `ETag` + `Cache-Control: no-cache` on read-only `GET /api/*` routes (returning `304 Not Modified` on matching `If-None-Match`, excluding `/api/admin/*` and `/api/data-version`).
- **State Reload Discipline:** Other modules must access loaded datasets/models strictly via `state.<attr>` (never `from src.api.state import ...`) so middleware `_reload_if_data_changed` updates take effect seamlessly.
- **Fast Incremental Refresh (`match_refresh.py`, `server.py`):** Single-match and pending-batch refresh write PulseLive JSON and update SQLite + runtime caches immediately (~1 s), queueing derived Parquet/feature rebuilds asynchronously. On server startup (`lifespan`), a non-blocking daemon check automatically triggers background refreshes when active competitions have overdue uncompleted matches (skipped under `pytest` or `PLM_AUTO_REFRESH_ON_STARTUP=0`).
- **Unified Prediction Paths:** `compute_match_prediction` ([`prediction_service.py`](prediction_service.py)) serves Premier League (`outcome_models_v1`, 1X2-aligned `goals_models_v1`, 5 gated count models); `compute_league_prediction` ([`league_prediction.py`](league_prediction.py)) serves configured `thestatsapi` national leagues (`has_model: true`); continental cups return 404.
- **Security Controls:** `require_admin_token` guards `/api/admin/*` routes when `PLM_ADMIN_TOKEN` is set; `cors_origins` restricts browser origins to localhost dev defaults or `PLM_CORS_ORIGINS`.

## API
- `GET /` — API service health/status banner (`server.py`).
- `GET /api/data-version`, `GET /api/competitions`, `GET /api/fixtures/pending`, `POST|GET /api/admin/*` — Metadata, single/batch match refresh & admin controls (`routes/meta.py`).
- `GET /api/predict`, `GET /api/model-audit` (PL only), `GET /api/benchmarks` — ML predictions & evaluations (`routes/predict.py`).
- `GET /api/fixtures`, `/api/fixtures/grouped`, `/api/fixtures/bracket`, `/api/standings`, `/api/referees*`, `/api/match/{match_id}/recent-form` (`routes/fixtures.py`).
- `GET /api/match/{match_id}/details`, `/api/match/{match_id}/odds` (`routes/matches.py`). Completed-match player ratings use `calculate_detailed_match_score`; `_parse_detail_events` credits goals from `G` and `P` (penalty) events, assists from the scoring event's `assistId` (the PL feed has no standalone assist event), and red cards from `R` and `YR` (second yellow) bookings; `_parse_stream_events` counts key passes from the second `playerIds` entry of "Assisted by" non-goal shot events (including `post`). Own goals (`O`) arrive under the team they count for; `_build_key_timeline` credits them to the side the scorer is not listed in (never flips the event team), so timeline goals add up to the final score.
- `GET /api/teams*`, `/api/players`, `/api/players/profile`, `/api/players/compare-data`, `/api/stats` (`routes/teams.py`, `routes/players.py`, `routes/stats.py`). `compare-data` season averages add `opta_*` keys (`_opta_compare_metrics`: per-90 rates and success percentages over the matches with Opta player stats, plus `opta_matches` / `opta_minutes`; all `None` under 45 Opta minutes).
