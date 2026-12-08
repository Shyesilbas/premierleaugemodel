#!/usr/bin/env python3
"""Export every read the frontend makes into static JSON files for the GitHub Pages demo.

The public demo has no server: each GET the frontend sends to ``/api/*`` is answered once here,
through the real FastAPI app (in-process, no network), and written to a file whose path
``static_file()`` derives from the URL. ``frontend/src/utils/staticData.js`` maps a URL to the same
path, so the two must stay in step (``tests/test_static_site.py`` pins the mapping).

Scope: the season-wide documents (teams, standings, fixtures, referees, stats, model audit) are
exported for every stored season of every competition; the per-entity documents (match details and
predictions, team profiles, referee details) for the newest ``--entity-seasons`` seasons, and the
player profiles of every national league (Premier League, Bundesliga), per season the player has a match in.

Incremental mode (``--keep-existing``, used by .github/workflows/pages.yml): the output directory
already holds the previous export. Only the ``--season`` seasons are exported again, and the details
and predictions of finished matches already written are kept. A closed season whose per-entity files were
never written gets its finished match pages (details and form, no predictions), its missing season-wide
documents (teams, standings, referees, stats) and its player profiles
once; a national league with a model also gets the pre-match prediction of every finished match of its closed seasons, written
again only when its production models change (``predictions:<competition>:<season>``) (``backfill:<competition>:<season>`` in the state, ``BACKFILL_VERSION``). Files that only change when a match
finishes are refreshed per competition only when its inputs changed (``competition_signature``:
fixtures, results, referee appointments, production models) or the last refresh is older than
``REFRESH_HOURS``; ``api/_export_state.json`` records both. Otherwise team, referee and player files
are kept, and of the unplayed matches only those kicking off within ``NEAR_KICKOFF_DAYS`` (lineups,
referee) are written again. Premier League player profiles (about 6,000 files) are refreshed the same
way, only for players with a current-season match; closed-season profiles are written once.

Usage:
    PYTHONPATH=. python3 scripts/ops/build_static_site.py --out site                                # full export
    PYTHONPATH=. python3 scripts/ops/build_static_site.py --out site --season 2026_27 --keep-existing
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")
_UNSAFE_PATH = re.compile(r"[^A-Za-z0-9._/-]")
_DROPPED_PARAMS = {"force_recalc"}
DEFAULT_COMPETITION = "premier_league"
VENUES = ("all", "home", "away")
REFRESH_HOURS = 24
# Bump to run the closed-season backfill again; it only fills files that are still missing.
# In incremental mode each closed season is backfilled once and then recorded in the export state.
BACKFILL_VERSION = 3  # v2: head-to-head files and fixture lists with per-team red cards; v3: manager modal files
# A competition whose closed seasons must be written again once: an upgrade rewrites its season-wide documents and
# match pages instead of keeping them. Bundesliga v4: referees, stadiums and player statistics added after its first export.
BACKFILL_VERSION_BY_COMPETITION = {"bundesliga": 4, "la_liga": 1, "serie_a": 1, "ligue_1": 1}


def backfill_version(competition: str) -> int:
    return BACKFILL_VERSION_BY_COMPETITION.get(competition, BACKFILL_VERSION)
# Bump when the match detail payload or the match rating formula changes: every finished match of the
# exported seasons is written again once (v2: assists, penalty goals, key passes, Opta player stats; v3: own goals credited to the right side; v4: gameweek in the metadata).
MATCH_PAGE_VERSION = 4
NEAR_KICKOFF_DAYS = 7
_TZ_OFFSETS = {"GMT": 0, "UTC": 0, "BST": 1, "CET": 1, "CEST": 2}
PLAYER_INPUTS = (
    "data/competitions/premier_league/processed/players_registry.json",
    "data/competitions/premier_league/processed/player_match_logs.json",
)


def static_file(url: str) -> str:
    """Relative file for a GET URL: ``/api/a?y=2&x=1`` -> ``api/a/x_1_y_2.json``, no query -> ``api/a/index.json``.

    The path is decoded and sanitized like the query. Blank values, ``force_recalc`` and
    ``competition=premier_league`` (the default) are dropped, the other query parameters are sorted and
    every character outside ``[A-Za-z0-9._-]`` becomes ``_``. Mirrored by ``staticPath`` in
    frontend/src/utils/staticData.js.
    """
    parts = urlsplit(url)
    path = _UNSAFE_PATH.sub("_", unquote(parts.path).strip("/"))
    pairs = [
        (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if value != "" and key not in _DROPPED_PARAMS and not (key == "competition" and value == DEFAULT_COMPETITION)
    ]
    query = urlencode(sorted(pairs))
    name = _UNSAFE.sub("_", query.replace("=", "_").replace("&", "_")) if query else "index"
    return f"{path}/{name}.json"


def _q(**params) -> str:
    """Query string without the None values, like ``withQuery`` in the frontend."""
    return urlencode({key: value for key, value in params.items() if value is not None and value != ""})


class Exporter:
    def __init__(self, out: Path, keep_existing: bool = False):
        from fastapi.testclient import TestClient

        from src.api.server import app

        # Not entered as a context manager: skips the startup refresh check. Server errors become 500s.
        self.client = TestClient(app, raise_server_exceptions=False)
        self.out = out
        self.keep_existing = keep_existing
        self.written = 0
        self.kept = 0
        self.bytes = 0
        self.missing: list[str] = []
        self.seen: set[str] = set()
        self.finished_manifest = out / "api" / "_finished_matches.json"
        self.state_file = out / "api" / "_export_state.json"
        self.prev_state: dict[str, dict] = {}
        self.new_state: dict[str, dict] = {}
        if keep_existing and self.state_file.exists():
            try:
                raw_state = json.loads(self.state_file.read_text(encoding="utf-8"))
                self.prev_state = raw_state if isinstance(raw_state, dict) else {}
            except (OSError, ValueError):
                self.prev_state = {}
        self.prev_finished: set[int] = set()
        self.exported_finished: set[int] = set()
        if keep_existing and self.finished_manifest.exists():
            try:
                raw = json.loads(self.finished_manifest.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    self.prev_finished = {int(mid) for mid in raw}
                    self.exported_finished = set(self.prev_finished)
            except (OSError, ValueError, TypeError):
                self.prev_finished = set()

    def save_finished_manifest(self) -> None:
        self.finished_manifest.parent.mkdir(parents=True, exist_ok=True)
        self.finished_manifest.write_text(
            json.dumps(sorted(self.exported_finished), separators=(",", ":")),
            encoding="utf-8",
        )

    def needs_refresh(self, key: str, signature: str) -> bool:
        """True unless the previous export was built from the same inputs less than ``REFRESH_HOURS`` ago."""
        prev = self.prev_state.get(key)
        refresh = True
        if self.keep_existing and isinstance(prev, dict) and prev.get("signature") == signature:
            try:
                exported_at = datetime.strptime(prev["exported_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                refresh = datetime.now(timezone.utc) - exported_at >= timedelta(hours=REFRESH_HOURS)
            except (KeyError, TypeError, ValueError):
                refresh = True
        if refresh:
            self.new_state[key] = {
                "signature": signature,
                "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
        return refresh

    def save_state(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps({**self.prev_state, **self.new_state}, sort_keys=True), encoding="utf-8")

    def get(self, url: str, optional: bool = False, once: bool = False):
        """Fetch ``url`` in-process and write it; ``once`` keeps a file the previous export already holds."""
        rel = static_file(url)
        path = self.out / rel
        if rel in self.seen:
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        self.seen.add(rel)
        if once and self.keep_existing and path.exists():
            self.kept += 1
            return None
        response = self.client.get(url)
        if response.status_code != 200:
            if not optional:
                self.missing.append(f"{response.status_code} {url}")
            return None
        payload = response.json()
        text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.written += 1
        self.bytes += len(text.encode("utf-8"))
        return payload


def stored_seasons() -> dict[str, list[str]]:
    """Newest-first seasons that hold matches, per competition key."""
    from src.competitions.registry import list_competitions
    from src.db.database import get_db

    conn = get_db()
    try:
        rows = conn.execute("SELECT DISTINCT competition_id, season FROM matches ORDER BY season DESC").fetchall()
    finally:
        conn.close()
    by_id: dict[int, list[str]] = {}
    for row in rows:
        by_id.setdefault(int(row[0]), []).append(str(row[1]))
    return {comp.key: by_id.get(comp.id, []) for comp in list_competitions()}


def _comp(competition: str) -> dict:
    return {} if competition == DEFAULT_COMPETITION else {"competition": competition}


def _matches(grouped) -> list[dict]:
    found = []
    for week in (grouped or {}).get("gameweeks", []):
        for day in week.get("days", []):
            found.extend(day.get("matches", []))
    return found


def kickoff_utc(match: dict) -> datetime | None:
    """Kickoff from ``kickoff_millis`` or a label like ``Sat 5 Dec 2026, 12:30 GMT``; None when unknown."""
    millis = match.get("kickoff_millis")
    if millis:
        return datetime.fromtimestamp(float(millis) / 1000.0, tz=timezone.utc)
    label = str(match.get("kickoff_label") or "").strip()
    parts = label.rsplit(" ", 1)
    offset = _TZ_OFFSETS.get(parts[-1], None) if len(parts) == 2 else None
    for text, fmt in ((parts[0] if offset is not None else label, "%a %d %b %Y, %H:%M"),
                      (str(match.get("day_label") or ""), "%a %d %b %Y")):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc) - timedelta(hours=offset or 0)
        except ValueError:
            continue
    return None


def competition_signature(competition: str, season: str) -> str:
    """What the per-entity files of one competition season read: fixtures, results, referees, kickoffs, models."""
    import hashlib

    from src.competitions.registry import get_competition
    from src.db.database import get_db

    comp_id = get_competition(competition).id
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT match_id, home_score IS NOT NULL AND away_score IS NOT NULL, referee_name, kickoff_label "
            "FROM matches WHERE competition_id = ? AND season = ? ORDER BY match_id",
            (comp_id, season),
        ).fetchall()
    finally:
        conn.close()
    finished = sum(1 for row in rows if row[1])
    digest = hashlib.sha256(repr([tuple(row) for row in rows]).encode("utf-8"))
    if competition != DEFAULT_COMPETITION and _is_national_league(competition):
        # team squads show the Transfermarkt values and portraits
        digest.update(league_player_inputs_signature(competition).encode("utf-8"))
    digest.update(models_digest(competition).encode("utf-8"))
    return f"{len(rows)}|{finished}|{digest.hexdigest()[:16]}"


def models_digest(competition: str) -> str:
    """Fingerprint of a competition's production model files (names and contents)."""
    import hashlib

    digest = hashlib.sha256()
    models = ROOT / "models" / "production" / competition
    if models.is_dir():
        for path in sorted(models.rglob("*")):
            if path.is_file():
                digest.update(path.name.encode("utf-8"))
                digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()[:16]


def _has_league_model(competition: str) -> bool:
    from src.competitions.registry import get_competition

    comp = get_competition(competition)
    return competition != DEFAULT_COMPETITION and comp.is_domestic and comp.has_model


def export_closed_season_predictions(ex: "Exporter", competition: str, season: str) -> None:
    """Walk-forward prediction of every finished match of a season of a national league with a model.

    The API serves a finished match from the walk-forward models of its season (fitted only on earlier seasons), on features
    that use only earlier matches (``shift(1)`` histories, Elo and table before kickoff). Written once per model fingerprint
    (``predictions:<competition>:<season>`` in the export state), so a retrained model rewrites them and an unchanged one costs
    nothing. A match with no walk-forward model (the first stored season) gets no file, and an earlier file of it is removed.
    A closed season's model tracking page (``/api/model-audit``, scored with those predictions) is written under the same rule.
    """
    from src.config import DEFAULT_SEASON
    from src.competitions.registry import get_competition
    from src.db.database import get_db

    signature = models_digest(competition)
    audit_key = f"audit:{competition}:{season}"  # the model tracking page of a closed season changes only with the models
    if season != DEFAULT_SEASON and not (ex.keep_existing and ex.prev_state.get(audit_key, {}).get("signature") == signature):
        ex.get("/api/model-audit?" + _q(season=season, **_comp(competition)), optional=True)
        ex.new_state[audit_key] = {"signature": signature, "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    key = f"predictions:{competition}:{season}"
    if ex.keep_existing and ex.prev_state.get(key, {}).get("signature") == signature:
        return
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT match_id, home_id, away_id FROM matches WHERE competition_id = ? AND season = ? "
            "AND home_score IS NOT NULL AND away_score IS NOT NULL ORDER BY match_id",
            (get_competition(competition).id, season),
        ).fetchall()
    finally:
        conn.close()
    for mid, home_id, away_id in rows:
        url = "/api/predict?" + _q(home_id=home_id, away_id=away_id, match_id=mid, season=None if season == DEFAULT_SEASON else season, **_comp(competition))
        if ex.get(url, optional=True) is None:
            (ex.out / static_file(url)).unlink(missing_ok=True)
    ex.new_state[key] = {"signature": signature, "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    print(f"  {competition} {season}: {len(rows)} walk-forward predictions requested", flush=True)


def export_season(ex: Exporter, competition: str, season: str, current: str, entity: bool) -> None:
    comp = _comp(competition)
    refresh = not entity or ex.needs_refresh(f"season:{competition}:{season}", competition_signature(competition, season))
    near_cutoff = datetime.now(timezone.utc) + timedelta(days=NEAR_KICKOFF_DAYS)
    kept_upcoming = 0
    teams = (ex.get("/api/teams?" + _q(season=season, **comp)) or {}).get("teams", [])
    ex.get("/api/standings?" + _q(season=season, **comp))
    ex.get("/api/fixtures/pending?" + _q(season=season, **comp))
    ex.get("/api/fixtures/bracket?" + _q(season=season, **comp), optional=True)
    staff = ex.get("/api/teams/staff?" + _q(season=season, **comp)) or {}
    ex.get("/api/teams/manager-changes?" + _q(season=season, **comp), optional=True)
    ex.get("/api/model-audit?" + _q(season=season, **comp))
    grouped = ex.get("/api/fixtures/grouped?" + _q(season=season, **comp))
    referees = ex.get("/api/referees?" + _q(season=season, **comp))
    stats = ex.get("/api/stats?" + _q(season=season, scope="season", **comp), optional=True)
    ex.get("/api/stats?" + _q(season=season, scope="week", **comp), optional=True)
    for week in (stats or {}).get("gameweeks", []):
        week = week if isinstance(week, int) else week.get("gameweek")
        if week is not None:
            ex.get("/api/stats?" + _q(season=season, scope="week", gameweek=week, **comp), optional=True)
    if not entity:
        return

    # Team and referee files only change when a match finishes (or a squad/staff update, caught by REFRESH_HOURS).
    keep = not refresh
    export_team_files(ex, competition, season, teams, once=keep)
    if competition == DEFAULT_COMPETITION or _is_national_league(competition):  # manager records cover league matches only
        export_manager_performance(ex, staff, once=keep)
    for match in _matches(grouped):
        mid = match.get("match_id")
        if mid is None:
            continue
        mid_int = int(mid)
        finished = match.get("home_score") is not None
        # Only skip when the match was already exported in a finished state; newly finished matches
        # must overwrite their earlier pre-match details/form/prediction snapshots.
        already_finished = finished and mid_int in ex.prev_finished
        if finished:
            # A finished page is written again when its Opta player stats arrive or settle, or the page version changes.
            match_key = f"match:{mid_int}"
            match_sig = finished_match_signature(mid_int)
            prev_match = ex.prev_state.get(match_key)
            if not (isinstance(prev_match, dict) and prev_match.get("signature") == match_sig):
                already_finished = False
                ex.new_state[match_key] = {
                    "signature": match_sig,
                    "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
        # An unplayed match far from kickoff only changes when a match finishes (form, Elo) or the fixtures
        # change; near kickoff its lineups and referee arrive, so those are always written again.
        kickoff = kickoff_utc(match)
        far_upcoming = not finished and keep and kickoff is not None and kickoff > near_cutoff
        once = already_finished or far_upcoming
        kept_upcoming += far_upcoming
        ex.get(f"/api/match/{mid}/details", optional=True, once=once)
        ex.get(f"/api/match/{mid}/recent-form", optional=True, once=once)
        ex.get(f"/api/match/{mid}/head-to-head", optional=True, once=once)
        if match.get("home_id") is not None and match.get("away_id") is not None:
            ex.get("/api/predict?" + _q(
                home_id=match["home_id"], away_id=match["away_id"], match_id=mid,
                season=None if season == current else season,
                **comp,
            ), optional=True, once=once)
        if finished:
            ex.exported_finished.add(mid_int)
    for referee in (referees or {}).get("referees", []):
        name = referee.get("referee_name")
        if name:
            ex.get(f"/api/referees/{quote(name, safe='')}?" + _q(season=season, **comp), optional=True, once=keep)
    print(
        f"  {competition} {season}: {'inputs changed, full refresh' if refresh else 'inputs unchanged'}"
        f"{'' if refresh else f', kept {kept_upcoming} unplayed matches beyond {NEAR_KICKOFF_DAYS} days'}",
        flush=True,
    )


def export_team_files(ex: Exporter, competition: str, season: str, teams: list, once: bool) -> None:
    """A season's per-team files: staff, profile, score states, attacking leaders, stored transfers and tactics."""
    comp = _comp(competition)
    stored_transfers = stored_team_transfers()
    for team in teams:
        tid = team["id"]
        ex.get("/api/teams/staff?" + _q(season=season, team_id=tid, **comp), optional=True, once=once)
        for team_season in (season, "all"):
            ex.get("/api/teams/profile?" + _q(team_id=tid, season=team_season, **comp), optional=True, once=once)
        if competition == DEFAULT_COMPETITION:  # score states need minute-by-minute events the other feeds lack
            ex.get("/api/teams/scenarios?" + _q(team_id=tid, season=season), optional=True, once=once)
        ex.get("/api/teams/attacking-leaders?" + _q(team_id=tid, season=season), optional=True, once=once)
        if (tid, season) in stored_transfers:  # stored only: the export never scrapes Transfermarkt
            ex.get(f"/api/teams/{tid}/transfers?" + _q(season=season), optional=True, once=once)
        for venue in VENUES:
            ex.get(
                "/api/teams/tactics?" + _q(team_id=tid, season=season, venue=None if venue == "all" else venue),
                optional=True,
                once=once,
            )


def export_manager_performance(ex: Exporter, staff: dict | None, once: bool) -> None:
    """The manager modal of each team's profile (all-season record of the season's manager against each opponent).

    The file does not depend on the season, so a manager who stayed is written once per run (``Exporter.seen``).
    """
    for team_id, manager in ((staff or {}).get("managers") or {}).items():
        if manager:
            ex.get(
                "/api/teams/manager-performance?" + _q(team_id=team_id, season="all", manager_name=manager),
                optional=True,
                once=once,
            )


def backfill_match_pages(ex: Exporter, competition: str, season: str, rewrite: bool = False) -> None:
    """Match details, pre-match form and head-to-head of a closed season's finished matches, each written only if missing.

    The season's fixture list is written again too, so it carries fields added since (per-team red cards). The
    season-wide documents (teams, standings, referees, season and week stats) are written only if missing: a
    competition added after the first full export (the Bundesliga) gets its closed-season tables once, and the files
    an earlier export already holds are kept. ``rewrite`` (a ``BACKFILL_VERSION_BY_COMPETITION`` upgrade) writes all
    of them again.
    """
    from src.competitions.registry import get_competition
    from src.db.database import get_db

    comp = _comp(competition)
    once = not rewrite
    teams = ex.get("/api/teams?" + _q(season=season, **comp), optional=True, once=once)
    ex.get("/api/standings?" + _q(season=season, **comp), optional=True, once=once)
    referees = ex.get("/api/referees?" + _q(season=season, **comp), optional=True, once=once)
    if competition in BACKFILL_VERSION_BY_COMPETITION:
        # a competition added later never had per-entity files for its closed seasons: team profiles, staff and
        # referee pages too (the Premier League got them from its first full export)
        if teams is None:
            teams = ex.get("/api/teams?" + _q(season=season, **comp), optional=True)
        for team in (teams or {}).get("teams", []):
            ex.get("/api/teams/staff?" + _q(season=season, team_id=team["id"], **comp), optional=True, once=once)
            ex.get("/api/teams/profile?" + _q(team_id=team["id"], season=season, **comp), optional=True, once=once)
        if referees is None:
            referees = ex.get("/api/referees?" + _q(season=season, **comp), optional=True)
        for referee in (referees or {}).get("referees", []):
            if referee.get("referee_name"):
                ex.get(f"/api/referees/{quote(referee['referee_name'], safe='')}?" + _q(season=season, **comp), optional=True, once=once)
    season_stats = ex.get("/api/stats?" + _q(season=season, scope="season", **comp), optional=True, once=once)
    ex.get("/api/stats?" + _q(season=season, scope="week", **comp), optional=True, once=once)
    for week in (season_stats or {}).get("gameweeks", []):
        week = week if isinstance(week, int) else week.get("gameweek")
        if week is not None:
            ex.get("/api/stats?" + _q(season=season, scope="week", gameweek=week, **comp), optional=True, once=once)
    ex.get("/api/fixtures/grouped?" + _q(season=season, **comp), optional=True)
    if competition == DEFAULT_COMPETITION:  # manager records cover league matches only
        staff = ex.get("/api/teams/staff?" + _q(season=season, **_comp(competition)), optional=True, once=once)
        if staff is None:  # kept from an earlier export: read it back (the second call hits ``seen``)
            staff = ex.get("/api/teams/staff?" + _q(season=season, **_comp(competition)), optional=True)
        export_manager_performance(ex, staff, once=once)

    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT match_id FROM matches WHERE competition_id = ? AND season = ? "
            "AND home_score IS NOT NULL AND away_score IS NOT NULL ORDER BY match_id",
            (get_competition(competition).id, season),
        ).fetchall()
    finally:
        conn.close()
    for (mid,) in rows:
        ex.get(f"/api/match/{mid}/details", optional=True, once=once)
        ex.get(f"/api/match/{mid}/recent-form", optional=True, once=once)
        ex.get(f"/api/match/{mid}/head-to-head", optional=True, once=once)
        ex.exported_finished.add(int(mid))


def finished_match_signature(match_id: int) -> str:
    """What a finished match page is built from beyond the result: the page version and the Opta player stats file."""
    from src.config import MATCHES_RAW_DIR
    from src.ingest.files import resolve_match_file

    path = resolve_match_file(MATCHES_RAW_DIR, match_id, "playerstats")
    return f"v{MATCH_PAGE_VERSION}|{path.stat().st_mtime_ns if path is not None else '-'}"


def player_inputs_signature() -> str:
    """Finished PL matches plus the size of the player registry and match logs: what player profiles read."""
    from src.db.database import get_db

    conn = get_db()
    try:
        finished = conn.execute(
            "SELECT COUNT(*), MAX(match_date) FROM matches "
            "WHERE competition_id = 39 AND home_score IS NOT NULL AND away_score IS NOT NULL"
        ).fetchone()
    finally:
        conn.close()
    sizes = [(ROOT / rel).stat().st_size if (ROOT / rel).exists() else 0 for rel in PLAYER_INPUTS]
    return f"{finished[0]}|{finished[1]}|{sizes}"


def current_season_player_ids(current: str) -> set[str]:
    """Players with at least one match log in ``current``: the only profiles that can still change."""
    return {pid for pid, seasons in player_log_seasons().items() if current in seasons}


def player_log_seasons() -> dict[str, set[str]]:
    """Seasons each player has a match log in, keyed by player id."""
    from src.api import state

    state.get_player_match_logs(0)
    logs = state._player_logs_dict or {}
    return {str(pid): {str(row.get("season")) for row in rows or []} for pid, rows in logs.items()}


def _is_national_league(competition: str) -> bool:
    from src.competitions.registry import get_competition
    return get_competition(competition).is_domestic


def league_player_inputs_signature(competition: str) -> str:
    """A national league without PulseLive data: its finished matches plus the Transfermarkt rows its squads read."""
    from src.competitions.registry import get_competition
    from src.db.database import get_db

    from src.db.database import ensure_market_value_tables

    comp_id = get_competition(competition).id
    conn = get_db()
    try:
        ensure_market_value_tables(conn)
        finished = conn.execute(
            "SELECT COUNT(*), MAX(match_date) FROM matches WHERE competition_id = ? AND home_score IS NOT NULL AND away_score IS NOT NULL",
            (comp_id,),
        ).fetchone()
        # the values themselves, not updated_at: CI reloads the stored Transfermarkt pages on every run
        values = conn.execute(
            "SELECT COUNT(*), SUM(market_value), COUNT(photo_url) FROM player_market_values WHERE competition_id = ?", (comp_id,)
        ).fetchone()
    finally:
        conn.close()
    return f"{finished[0]}|{finished[1]}|{values[0]}|{values[1]}|{values[2]}"


def stored_team_transfers() -> set[tuple[int, str]]:
    """(team id, season) pairs whose Transfermarkt transfers are stored (``team_season_transfers_cache``; the current
    season also in the older ``team_transfers_cache``), the only ones the export asks for."""
    from src.config import DEFAULT_SEASON
    from src.db.database import get_db

    conn = get_db()
    try:
        pairs = {(int(r[0]), str(r[1])) for r in conn.execute("SELECT team_id, season FROM team_season_transfers_cache WHERE data_json IS NOT NULL")}
        try:
            pairs |= {(int(r[0]), DEFAULT_SEASON) for r in conn.execute("SELECT team_id FROM team_transfers_cache WHERE data_json IS NOT NULL")}
        except Exception:
            pass
        return pairs
    except Exception:  # table not created yet
        return set()
    finally:
        conn.close()


def stored_market_value_histories() -> set[str]:
    """Transfermarkt ids whose market value history is already in ``player_market_value_history_cache``."""
    from src.db.database import get_db

    conn = get_db()
    try:
        return {str(r[0]) for r in conn.execute("SELECT tm_id FROM player_market_value_history_cache WHERE data_json IS NOT NULL")}
    except Exception:  # table not created yet: nothing stored
        return set()
    finally:
        conn.close()


def export_players(ex: Exporter, competition: str, seasons: list[str], current: str) -> None:
    """Player profiles; in incremental mode only current-season players are written again, and only when inputs changed.

    The Premier League reads its player registry and match logs; another national league (Bundesliga) reads the
    seasons each player appears in from its compare data, and its market value history files are keyed by the
    Transfermarkt id the profile carries (``tm_id``)."""
    comp = _comp(competition)
    compare = ex.get("/api/players/compare-data?" + _q(**comp), optional=True) or {}
    stored_histories = stored_market_value_histories()
    profiles = compare.get("profiles", [])
    is_pl = competition == DEFAULT_COMPETITION
    if is_pl:
        signature = player_inputs_signature()
        active = current_season_player_ids(current)
        played = player_log_seasons()
    else:
        signature = league_player_inputs_signature(competition)
        played = {str(pid): {s for s in seasons_of if s != "all"} for pid, seasons_of in (compare.get("averages") or {}).items()}
        active = {pid for pid, seasons_of in played.items() if current in seasons_of}
    refresh = ex.needs_refresh(f"players:{competition}", signature)
    print(
        f"  player profiles: {len(profiles)} players, {len(active)} played in {current}; "
        f"{'refreshing those' if refresh else 'inputs unchanged, keeping existing files'}",
        flush=True,
    )
    for player in profiles:
        pid = player.get("id")
        if pid is None:
            continue
        # Players without a current-season match are fixed: written once, never again.
        once = not (refresh and str(pid) in active)
        for season in seasons + ["all"]:
            # A closed season without a match of this player has no profile page to open.
            if season not in (current, "all") and season not in played.get(str(pid), ()):
                continue
            # Closed seasons never change either.
            ex.get(
                "/api/players/profile?" + _q(player_id=pid, season=season, **comp),
                optional=True,
                once=once or season not in (current, "all"),
            )
        if is_pl:
            ex.get(f"/api/players/{pid}/market-value-history?" + _q(name=player.get("name")), optional=True, once=once)
        elif player.get("tm_id") and player.get("market_value_eur") and str(player["tm_id"]) in stored_histories:
            # the modal asks by Transfermarkt id (the feed id is numeric too) with the feed's spelling of the name;
            # only histories already stored, so the export never calls Transfermarkt (one request per player,
            # up to 4 s a player); a player whose history arrives later gets the file then (it is still missing)
            ex.get(f"/api/players/{player['tm_id']}/market-value-history?" + _q(name=player.get("name")), optional=True, once=once)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, type=Path, help="directory that receives api/... files")
    parser.add_argument("--season", action="append", help="season to export (repeatable; default all stored)")
    parser.add_argument("--entity-seasons", type=int, default=2, help="newest seasons that also get per-entity files")
    parser.add_argument("--competitions", default="", help="comma-separated competition keys (default: all)")
    parser.add_argument("--keep-existing", action="store_true", help="keep details of finished matches already in --out")
    args = parser.parse_args()

    logging.disable(logging.CRITICAL)
    started = time.time()
    ex = Exporter(args.out, keep_existing=args.keep_existing)
    ex.get("/api/competitions")
    ex.get("/api/data-version")
    ex.get("/api/benchmarks", optional=True)

    from src.config import DEFAULT_SEASON

    wanted = {key for key in args.competitions.split(",") if key}
    for competition, seasons in stored_seasons().items():
        if wanted and competition not in wanted:
            continue
        newest = seasons[: args.entity_seasons]
        ex.get("/api/teams?" + _q(season="all", **_comp(competition)), optional=True)  # club directory of every season
        player_seasons = []
        for season in seasons:
            if _has_league_model(competition):
                export_closed_season_predictions(ex, competition, season)
            if args.season and season not in args.season:
                # Incremental runs export only --season; a closed season that never got its match pages
                # and player profiles is backfilled once (no predictions, team or referee files), then remembered.
                backfill_key = f"backfill:{competition}:{season}"
                version = f"v{backfill_version(competition)}"
                previous = ex.prev_state.get(backfill_key, {}).get("signature")
                if not ex.keep_existing or previous == version:
                    if ex.keep_existing and _is_national_league(competition):
                        # the manager modal of that season's managers and the season's team files (team profile tab,
                        # manager changes; added after the first backfill), each file once
                        staff = ex.get("/api/teams/staff?" + _q(season=season, **_comp(competition)), optional=True)
                        export_manager_performance(ex, staff, once=True)
                        ex.get("/api/teams/manager-changes?" + _q(season=season, **_comp(competition)), optional=True, once=True)
                        teams = (ex.get("/api/teams?" + _q(season=season, **_comp(competition)), optional=True) or {}).get("teams", [])
                        export_team_files(ex, competition, season, teams, once=True)
                    continue
                # an earlier backfill of this season under an older competition version: rewrite instead of keep
                backfill_match_pages(ex, competition, season, rewrite=previous is not None and competition in BACKFILL_VERSION_BY_COMPETITION)
                ex.new_state[backfill_key] = {
                    "signature": version,
                    "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                print(f"  {competition} {season}: backfilled, {ex.written} files so far ({time.time() - started:.0f}s)", flush=True)
                player_seasons.append(season)
                continue
            export_season(ex, competition, season, DEFAULT_SEASON, entity=season in newest)
            print(f"  {competition} {season}: {ex.written} files so far ({time.time() - started:.0f}s)", flush=True)
            if season in newest:
                player_seasons.append(season)
        if competition == DEFAULT_COMPETITION or _is_national_league(competition):
            export_players(ex, competition, player_seasons, DEFAULT_SEASON)
            print(f"  {competition} players: {ex.written} files so far ({time.time() - started:.0f}s)", flush=True)

    ex.save_finished_manifest()
    ex.save_state()
    print(f"Static export: {ex.written} files written, {ex.kept} kept, {ex.bytes / 1e6:.1f} MB in {time.time() - started:.0f}s; {len(ex.missing)} URLs without data")
    for line in ex.missing[:30]:
        print("  without data:", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
