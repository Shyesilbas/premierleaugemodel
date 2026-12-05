# Ingest Module

Fetches raw fixtures, match statistics, event streams, official lineups, xG, betting odds, club badges, and Transfermarkt valuations across supported competitions using atomic writes and per-competition locks.

> [!NOTE]
> **Related Documentation & Runbooks:**
> - **Source Map & CLI Catalog:** [`docs/data_sources.md`](../../docs/data_sources.md) · [`docs/scripts_reference.md`](../../docs/scripts_reference.md)
> - **Key Entry Points:** [`__main__.py`](__main__.py) · [`sync_season_data.py`](sync_season_data.py) · [`sync_prematch_lineups.py`](sync_prematch_lineups.py) · [`sync_competition.py`](sync_competition.py) · [`raw_store.py`](raw_store.py) · [`files.py`](files.py) · [`provider_factory.py`](provider_factory.py)

## Business Rules & Invariants
- **CLI Registry Parity:** Every runnable tool under `src/ingest/` must support `--help` cleanly and appear in `TOOLS` inside [`__main__.py`](__main__.py) and [`docs/data_sources.md`](../../docs/data_sources.md) (verified by `tests/test_docs.py` and `tests/test_cli_help.py`).
- **Atomic File Writes & Locks:** Use `atomic_write_json` ([`files.py`](files.py)) or `write_json` ([`raw_store.py`](raw_store.py)) and guard competition syncs with `competition_lock` (`CompetitionSyncRunning`).
- **Provider Separation & ID Offsets:** PulseLive serves Premier League (`fetch_season_data.py`), UEFA + TheStatsAPI serve UCL/UEL (`sync_competition_data.py`, `sync_thestatsapi_competition.py`), and TheStatsAPI + openfootball support optional national leagues (`fetch_thestatsapi_league.py`, `load_thestatsapi_league.py`, `fetch_openfootball_schedule.py`).
- **Secrets via Environment Only:** `THESTATSAPI_API_KEY` and `API_FOOTBALL_KEY` are read strictly from environment variables. The API server passes its own environment to the sync subprocess, so the key must be exported in the shell that starts `start.py` / uvicorn; otherwise the UCL/UEL sync updates scores from UEFA but no player statistics, and says so in `SYNC_RESULT.warnings`.
- **UEFA cup sync scope:** `sync_competition.sync_uefa_cup` fetches only missing per-match payloads, then re-fetches every club's `team_stats` (season totals) whenever new match data arrived; squads are fetched only for clubs not stored yet (`sync_thestatsapi_competition --refresh` re-fetches everything).
- **Opta player match stats (PL):** `sync_season_data` (and the single-match refresh in `src/api/match_refresh.py`) fetches `<match>_playerstats.json.gz` via `fetch_match_player_stats` for finished matches kicking off on or after `PLAYER_STATS_SINCE` (5 Dec 2026; earlier matches are never backfilled): one request per participant, about 30 per match. A file written less than `PLAYER_STATS_SETTLE_HOURS` (4) after kickoff is fetched once more after that; a single failed player request drops the whole match so the next sync retries it. The file feeds only the match page and its rating, not the derived datasets or models.
- **Change rule:** When adding or retiring a script, update `TOOLS` in [`__main__.py`](__main__.py), [`docs/data_sources.md`](../../docs/data_sources.md), and [`docs/scripts_reference.md`](../../docs/scripts_reference.md).
