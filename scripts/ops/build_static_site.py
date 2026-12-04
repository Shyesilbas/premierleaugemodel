#!/usr/bin/env python3
"""Export every read the frontend makes into static JSON files for the GitHub Pages demo.

The public demo has no server: each GET the frontend sends to ``/api/*`` is answered once here,
through the real FastAPI app (in-process, no network), and written to a file whose path
``static_file()`` derives from the URL. ``frontend/src/utils/staticData.js`` maps a URL to the same
path, so the two must stay in step (``tests/test_static_site.py`` pins the mapping).

Scope: the season-wide documents (teams, standings, fixtures, referees, stats, model audit) are
exported for every stored season of every competition; the per-entity documents (match details and
predictions, team profiles, referee details) for the newest ``--entity-seasons`` seasons, and the
player profiles for the Premier League only.

Incremental mode (``--keep-existing``, used by .github/workflows/pages.yml): the output directory
already holds the previous export. Only the ``--season`` seasons are exported again, and the details
and predictions of finished matches already written are kept.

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


def export_season(ex: Exporter, competition: str, season: str, current: str, entity: bool) -> None:
    comp = _comp(competition)
    teams = (ex.get("/api/teams?" + _q(season=season, **comp)) or {}).get("teams", [])
    ex.get("/api/standings?" + _q(season=season, **comp))
    ex.get("/api/fixtures/pending?" + _q(season=season, **comp))
    ex.get("/api/fixtures/bracket?" + _q(season=season, **comp), optional=True)
    ex.get("/api/teams/staff?" + _q(season=season, **comp))
    ex.get("/api/teams/manager-changes?" + _q(season=season), optional=True)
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

    for team in teams:
        tid = team["id"]
        ex.get("/api/teams/staff?" + _q(season=season, team_id=tid, **comp), optional=True)
        for team_season in (season, "all"):
            ex.get("/api/teams/profile?" + _q(team_id=tid, season=team_season, **comp), optional=True)
        ex.get("/api/teams/scenarios?" + _q(team_id=tid, season=season), optional=True)
        ex.get("/api/teams/attacking-leaders?" + _q(team_id=tid, season=season), optional=True)
        ex.get(f"/api/teams/{tid}/transfers?" + _q(season=season), optional=True)
        for venue in VENUES:
            ex.get("/api/teams/tactics?" + _q(team_id=tid, season=season, venue=None if venue == "all" else venue), optional=True)
    for match in _matches(grouped):
        mid = match.get("match_id")
        if mid is None:
            continue
        mid_int = int(mid)
        finished = match.get("home_score") is not None
        # Only skip when the match was already exported in a finished state; newly finished matches
        # must overwrite their earlier pre-match details/form/prediction snapshots.
        already_finished = finished and mid_int in ex.prev_finished
        ex.get(f"/api/match/{mid}/details", optional=True, once=already_finished)
        ex.get(f"/api/match/{mid}/recent-form", optional=True, once=already_finished)
        if match.get("home_id") is not None and match.get("away_id") is not None:
            ex.get("/api/predict?" + _q(
                home_id=match["home_id"], away_id=match["away_id"], match_id=mid,
                season=None if season == current else season,
                **comp,
            ), optional=True, once=already_finished)
        if finished:
            ex.exported_finished.add(mid_int)
    for referee in (referees or {}).get("referees", []):
        name = referee.get("referee_name")
        if name:
            ex.get(f"/api/referees/{quote(name, safe='')}?" + _q(season=season, **comp), optional=True)


def export_players(ex: Exporter, competition: str, seasons: list[str]) -> None:
    comp = _comp(competition)
    compare = ex.get("/api/players/compare-data?" + _q(**comp), optional=True) or {}
    for player in compare.get("profiles", []):
        pid = player.get("id")
        if pid is None:
            continue
        for season in seasons + ["all"]:
            ex.get("/api/players/profile?" + _q(player_id=pid, season=season, **comp), optional=True)
        ex.get(f"/api/players/{pid}/market-value-history?" + _q(name=player.get("name")), optional=True)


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
        for season in seasons:
            if args.season and season not in args.season:
                continue
            export_season(ex, competition, season, DEFAULT_SEASON, entity=season in newest)
            print(f"  {competition} {season}: {ex.written} files so far ({time.time() - started:.0f}s)", flush=True)
        if competition == DEFAULT_COMPETITION:
            export_players(ex, competition, [s for s in newest if not args.season or s in args.season])

    ex.save_finished_manifest()
    print(f"Static export: {ex.written} files written, {ex.kept} kept, {ex.bytes / 1e6:.1f} MB in {time.time() - started:.0f}s; {len(ex.missing)} URLs without data")
    for line in ex.missing[:30]:
        print("  without data:", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
