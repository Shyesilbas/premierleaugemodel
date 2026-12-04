"""The static demo maps each API URL to a file; frontend/src/utils/staticData.js must map it the same way."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_static_site", ROOT / "scripts" / "ops" / "build_static_site.py")
site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(site)

# Same cases as the staticPath comment in staticData.js; change both together.
CASES = {
    "/api/competitions": "api/competitions/index.json",
    "/api/stats?season=2026_27&scope=week&gameweek=3": "api/stats/gameweek_3_scope_week_season_2026_27.json",
    "/api/standings?season=2025_26&competition=premier_league&force_recalc=true&x=": "api/standings/season_2025_26.json",
    "/api/teams?competition=champions_league&season=2025_26": "api/teams/competition_champions_league_season_2025_26.json",
    "/api/referees/Michael%20Oliver?season=2026_27": "api/referees/Michael_Oliver/season_2026_27.json",
}


def test_static_file_mapping():
    for url, expected in CASES.items():
        assert site.static_file(url) == expected


def test_javascript_mapping_matches():
    source = (ROOT / "frontend" / "src" / "utils" / "staticData.js").read_text(encoding="utf-8")
    assert "params.sort()" in source and "replace(/[=&]/g, '_')" in source
    assert "[^A-Za-z0-9._-]" in source and "[^A-Za-z0-9._/-]" in source
    assert "force_recalc" in source and "premier_league" in source
