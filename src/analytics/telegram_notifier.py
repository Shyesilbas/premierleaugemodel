#!/usr/bin/env python3
"""Send pre-match forecast and weekly scorecard summaries to Telegram.

``--competition`` (default ``premier_league``) picks the league: a national league with a model (Bundesliga, La Liga,
Serie A) reads its own forecast log and scorecard (``prospective_1x2_benchmark.targets``) and its matches from SQLite.
A national league is notified once per match: pre-match forecasts and results already sent are kept in
``reports/telegram_notified_league.json``, and a result is only sent for a match that has a pre-kickoff forecast. Its weekly
summary is sent once per ISO week, on the first run from Tuesday on (the same file records the week).

Reads credentials from ``TELEGRAM_BOT_TOKEN`` and ``TELEGRAM_CHAT_ID``.
When either variable is unset, exits cleanly with status 0 so CI/automation
workflows remain non-blocking.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from src.config import DB_PATH, MATCHES_RAW_DIR, MATCHES_SUMMARY_PATH, PROCESSED_DIR, REPORTS_DIR

FORECAST_LOG = PROCESSED_DIR / "1x2_forecast_log.jsonl"
SCORECARD_PATH = REPORTS_DIR / "prospective_1x2_scorecard.json"
NOTIFIED_RESULTS_PATH = REPORTS_DIR / "telegram_notified_results.json"
NOTIFIED_LEAGUE_PATH = REPORTS_DIR / "telegram_notified_league.json"
PREMIER_LEAGUE = "premier_league"


def competition_info(competition: str = PREMIER_LEAGUE) -> Tuple[int, str, str]:
    """(competition id, display name, short referee label) of a competition key."""
    if competition == PREMIER_LEAGUE:
        return 39, "Premier League", "PL"
    from src.competitions.registry import get_competition

    comp = get_competition(competition)
    return comp.id, comp.name, comp.name
ISTANBUL_TZ = timezone(timedelta(hours=3))
TELEGRAM_MAX_CHARS = 4000


def _parse_iso_utc(value: Any) -> Optional[datetime]:
    if not value:
        return None
    raw = str(value).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_tsi(value: Any) -> str:
    dt = _parse_iso_utc(value)
    if dt is None:
        return "?"
    return dt.astimezone(ISTANBUL_TZ).strftime("%d.%m.%Y %H:%M TSI")


def _read_recent_forecasts(
    log_path: Path = FORECAST_LOG,
    *,
    since_minutes: float = 15.0,
    now_utc: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Return latest forecast record per match logged within ``since_minutes``."""
    if not log_path.exists():
        return []
    now = now_utc or datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=since_minutes)

    latest_by_match: Dict[str, Dict[str, Any]] = {}
    with log_path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            made_at = _parse_iso_utc(row.get("prediction_made_at_utc"))
            if made_at is None or made_at < cutoff:
                continue
            key = str(row.get("match_id", ""))
            if key:
                latest_by_match[key] = row

    return sorted(
        latest_by_match.values(),
        key=lambda r: (_parse_iso_utc(r.get("kickoff_utc")) or datetime.max.replace(tzinfo=timezone.utc), str(r.get("match_id", ""))),
    )


def _extract_player_name(player: Dict[str, Any]) -> str:
    name = player.get("name")
    if isinstance(name, dict):
        display = str(name.get("display") or "").strip()
        if display:
            return display
        parts = [str(name.get("first") or "").strip(), str(name.get("last") or "").strip()]
        joined = " ".join(p for p in parts if p)
        if joined:
            return joined
    elif isinstance(name, str) and name.strip():
        return name.strip()
    return str(player.get("playerName") or "").strip()


def _extract_main_referee(officials: Any) -> Optional[str]:
    if not isinstance(officials, list):
        return None
    for entry in officials:
        if not isinstance(entry, dict):
            continue
        role = str(entry.get("role") or "").upper()
        typ = str(entry.get("type") or "").lower()
        if role == "MAIN" or typ == "referee":
            nested = entry.get("matchOfficial") if isinstance(entry.get("matchOfficial"), dict) else entry
            name = nested.get("name")
            if isinstance(name, dict):
                display = str(name.get("display") or "").strip()
                if display:
                    return display
            elif isinstance(name, str) and name.strip():
                return name.strip()
    return None


def _load_match_details_json(match_id: Any, matches_raw_dir: Path = MATCHES_RAW_DIR) -> Dict[str, Any]:
    if not match_id:
        return {}
    from src.ingest.files import read_json_file, resolve_match_file

    try:
        details_path = resolve_match_file(matches_raw_dir, int(match_id), "details")
    except (TypeError, ValueError):
        return {}
    if details_path is None:
        return {}
    try:
        data = read_json_file(details_path)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _load_referee_stats(
    match_id: Any,
    *,
    details: Optional[Dict[str, Any]] = None,
    db_path: Path = DB_PATH,
    competition_id: int = 39,
) -> Optional[Dict[str, Any]]:
    """Resolve main referee and compute his career foul/card averages in this competition from SQLite."""
    ref_name = _extract_main_referee((details or {}).get("matchOfficials"))
    if not db_path.exists():
        return {"name": ref_name, "matches": 0} if ref_name else None

    try:
        with closing(sqlite3.connect(db_path)) as conn:
            if not ref_name and match_id:
                row = conn.execute(
                    "SELECT referee_name FROM matches WHERE match_id = ? LIMIT 1",
                    (int(match_id),),
                ).fetchone()
                if row and row[0] and str(row[0]).strip().lower() not in {"", "unknown", "none"}:
                    ref_name = str(row[0]).strip()
            if not ref_name:
                return None

            stats = conn.execute(
                """
                SELECT COUNT(*), AVG(total_fouls), AVG(total_cards), AVG(total_yellow_cards), AVG(total_red_cards)
                FROM matches
                WHERE competition_id = ?
                  AND status = 'COMPLETED'
                  AND LOWER(TRIM(COALESCE(referee_name, ''))) = LOWER(TRIM(?))
                """,
                (competition_id, ref_name),
            ).fetchone()
            n_matches = int(stats[0] or 0) if stats else 0
            return {
                "name": ref_name,
                "matches": n_matches,
                "avg_fouls": float(stats[1]) if stats and stats[1] is not None else None,
                "avg_cards": float(stats[2]) if stats and stats[2] is not None else None,
                "avg_yellow": float(stats[3]) if stats and stats[3] is not None else None,
                "avg_red": float(stats[4]) if stats and stats[4] is not None else None,
            }
    except (sqlite3.Error, TypeError, ValueError):
        return {"name": ref_name, "matches": 0} if ref_name else None


def _load_team_shot_averages(
    home_id: Any,
    away_id: Any,
    season: Any,
    *,
    summary_path: Path = MATCHES_SUMMARY_PATH,
) -> Dict[str, Tuple[float, Optional[float]]]:
    """Compute per-match total shots and shots-on-target averages for home and away teams."""
    if not summary_path.exists() or home_id is None or away_id is None:
        return {}
    try:
        import pyarrow.parquet as pq

        wanted = [
            "season",
            "home_id",
            "away_id",
            "home_score",
            "home_total_scoring_att",
            "away_total_scoring_att",
            "home_ontarget_scoring_att",
            "away_ontarget_scoring_att",
        ]
        schema_names = set(pq.read_schema(summary_path).names)
        cols = [c for c in wanted if c in schema_names]
        if not {"home_id", "away_id", "home_total_scoring_att", "away_total_scoring_att"}.issubset(cols):
            return {}
        df = pq.read_table(summary_path, columns=cols, use_threads=False).to_pandas()
    except Exception:
        return {}

    if "home_score" in df.columns:
        df = df[df["home_score"].notna()]
    if df.empty:
        return {}

    season_str = str(season or "").strip()
    season_df = df[df["season"].astype(str) == season_str] if (season_str and "season" in df.columns) else df

    out: Dict[str, Tuple[float, Optional[float]]] = {}
    has_sot = {"home_ontarget_scoring_att", "away_ontarget_scoring_att"}.issubset(df.columns)

    for side, raw_tid in (("home", home_id), ("away", away_id)):
        try:
            tid = int(raw_tid)
        except (TypeError, ValueError):
            continue
        for scope in (season_df, df):
            h_rows = scope[scope["home_id"] == tid]
            a_rows = scope[scope["away_id"] == tid]
            shots_vals = list(h_rows["home_total_scoring_att"].dropna().astype(float)) + list(
                a_rows["away_total_scoring_att"].dropna().astype(float)
            )
            if not shots_vals:
                continue
            avg_shots = sum(shots_vals) / len(shots_vals)
            avg_sot = None
            if has_sot:
                sot_vals = list(h_rows["home_ontarget_scoring_att"].dropna().astype(float)) + list(
                    a_rows["away_ontarget_scoring_att"].dropna().astype(float)
                )
                if sot_vals:
                    avg_sot = sum(sot_vals) / len(sot_vals)
            out[side] = (avg_shots, avg_sot)
            break
    return out


def _load_official_lineups(
    match_id: Any,
    home_id: Any,
    away_id: Any,
    *,
    matches_raw_dir: Path = MATCHES_RAW_DIR,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Read official starting XI names and formations from cached PulseLive match details JSON."""
    payload = details if details is not None else _load_match_details_json(match_id, matches_raw_dir)
    if not payload:
        return {}

    teams_info = payload.get("teams") or []
    by_team_id: Dict[int, Dict[str, Any]] = {}
    ordered_entries: List[Dict[str, Any]] = []
    for idx, tl in enumerate(payload.get("teamLists") or []):
        if not isinstance(tl, dict):
            continue
        raw_lineup = tl.get("lineup") or []
        names = [_extract_player_name(p) for p in raw_lineup if isinstance(p, dict)]
        names = [n for n in names if n]
        if len(names) < 7:
            continue
        formation = str((tl.get("formation") or {}).get("label") or "").strip()
        entry = {"formation": formation if formation and formation != "-" else "", "players": names}
        ordered_entries.append(entry)

        t_id = tl.get("teamId")
        if not t_id and idx < len(teams_info) and isinstance(teams_info[idx], dict):
            t_id = (teams_info[idx].get("team") or {}).get("id")
        if t_id is not None:
            try:
                by_team_id[int(t_id)] = entry
            except (TypeError, ValueError):
                pass

    out: Dict[str, Dict[str, Any]] = {}
    for side, tid, fallback_idx in (("home", home_id, 0), ("away", away_id, 1)):
        entry = None
        if tid is not None:
            try:
                entry = by_team_id.get(int(tid))
            except (TypeError, ValueError):
                entry = None
        if entry is None and fallback_idx < len(ordered_entries):
            entry = ordered_entries[fallback_idx]
        if entry:
            out[side] = entry
    return out


def _format_single_match_block(
    row: Dict[str, Any],
    *,
    matches_raw_dir: Path = MATCHES_RAW_DIR,
    db_path: Path = DB_PATH,
    summary_path: Path = MATCHES_SUMMARY_PATH,
    competition: str = PREMIER_LEAGUE,
) -> str:
    competition_id, _, ref_label = competition_info(competition)
    is_premier = competition == PREMIER_LEAGUE
    home = html.escape(str(row.get("home_name") or "Ev"))
    away = html.escape(str(row.get("away_name") or "Dep"))
    ko_label = _format_tsi(row.get("kickoff_utc"))
    xi_tag = ("Resmi Ilk 11" if row.get("lineup_confirmed") else "Tahmini Kadro") if is_premier else None

    probs = row.get("probabilities") or []
    if len(probs) == 3:
        p_h, p_d, p_a = (float(probs[0]) * 100.0, float(probs[1]) * 100.0, float(probs[2]) * 100.0)
        labels = [("1 (Ev)", p_h), ("X (Ber)", p_d), ("2 (Dep)", p_a)]
        fav_label, fav_pct = max(labels, key=lambda item: item[1])
        line_1x2 = f"1X2: Ev %{p_h:.1f} | Ber %{p_d:.1f} | Dep %{p_a:.1f} (Favori: {fav_label} %{fav_pct:.1f})"
    else:
        line_1x2 = "1X2: veri yok"

    lines = [
        f"<b>{home} vs {away}</b>" + (f" [{xi_tag}]" if xi_tag else ""),
        f"Baslama: <code>{ko_label}</code>",
        f"- {line_1x2}",
    ]

    goals = row.get("goal_markets") or {}
    goal_parts: List[str] = []
    for key, label in (("over_1.5", "1.5 Ust"), ("over_2.5", "2.5 Ust"), ("over_3.5", "3.5 Ust"), ("btts", "KG Var")):
        entry = goals.get(key)
        if isinstance(entry, dict) and entry.get("probability") is not None:
            pct = float(entry["probability"]) * 100.0
            goal_parts.append(f"{label} %{pct:.1f}")
    if goal_parts:
        lines.append(f"- Goller: {' | '.join(goal_parts)}")

    shots_pred = row.get("shots_prediction") or {}
    if isinstance(shots_pred, dict) and shots_pred.get("expected_total") is not None:
        s_tot = float(shots_pred["expected_total"])
        s_details: List[str] = []
        if shots_pred.get("expected_home") is not None and shots_pred.get("expected_away") is not None:
            s_details.append(f"Ev {float(shots_pred['expected_home']):.1f} - Dep {float(shots_pred['expected_away']):.1f}")
        if shots_pred.get("prob_over_24_5_pct") is not None:
            s_details.append(f"24.5 Ust %{float(shots_pred['prob_over_24_5_pct']):.1f}")
        s_extra = f" ({' | '.join(s_details)})" if s_details else ""
        lines.append(f"- Beklenen Sut: <b>{s_tot:.1f}</b>{s_extra}")

    shots = _load_team_shot_averages(row.get("home_id"), row.get("away_id"), row.get("season"), summary_path=summary_path) if is_premier else {}
    if shots:
        shot_parts: List[str] = []
        for side, team_label in (("home", home), ("away", away)):
            if side in shots:
                avg_s, avg_sot = shots[side]
                if avg_sot is not None:
                    shot_parts.append(f"{team_label} {avg_s:.1f} ({avg_sot:.1f} isabet)")
                else:
                    shot_parts.append(f"{team_label} {avg_s:.1f}")
        if shot_parts:
            season_tag = str(row.get("season") or "").replace("_", "/")
            prefix = f"Sut Ort. ({season_tag})" if season_tag else "Sut Ort."
            lines.append(f"- {prefix}: {' | '.join(shot_parts)}")

    details = _load_match_details_json(row.get("match_id"), matches_raw_dir) if is_premier else {}
    ref = _load_referee_stats(row.get("match_id"), details=details, db_path=db_path, competition_id=competition_id)
    if ref and ref.get("name"):
        ref_name = html.escape(str(ref["name"]))
        ref_parts: List[str] = []
        if ref.get("matches"):
            ref_parts.append(f"{ref['matches']} {ref_label} maci")
        if ref.get("avg_fouls") is not None:
            ref_parts.append(f"Ort. {ref['avg_fouls']:.1f} faul")
        if ref.get("avg_cards") is not None:
            ref_parts.append(f"{ref['avg_cards']:.2f} kart")
        detail_str = f" ({' | '.join(ref_parts)})" if ref_parts else ""
        lines.append(f"- Hakem: <b>{ref_name}</b>{detail_str}")

    lineups = _load_official_lineups(
        row.get("match_id"),
        row.get("home_id"),
        row.get("away_id"),
        matches_raw_dir=matches_raw_dir,
        details=details,
    ) if is_premier else {}
    for side, team_label in (("home", home), ("away", away)):
        entry = lineups.get(side)
        if not entry:
            continue
        form_suffix = f" ({html.escape(entry['formation'])})" if entry.get("formation") else ""
        players_str = ", ".join(html.escape(p) for p in entry["players"])
        lines.append(f"- <b>{team_label}{form_suffix}:</b> {players_str}")

    return "\n".join(lines)


def format_prematch_messages(
    rows: List[Dict[str, Any]],
    *,
    max_chars: int = TELEGRAM_MAX_CHARS,
    matches_raw_dir: Path = MATCHES_RAW_DIR,
    db_path: Path = DB_PATH,
    summary_path: Path = MATCHES_SUMMARY_PATH,
    competition: str = PREMIER_LEAGUE,
) -> List[str]:
    """Format one or more Telegram HTML messages from newly logged pre-match forecasts."""
    if not rows:
        return []
    header = f"<b>{competition_info(competition)[1]} Mac Oncesi Tahminleri ({len(rows)} mac)</b>"
    blocks = [
        _format_single_match_block(r, matches_raw_dir=matches_raw_dir, db_path=db_path, summary_path=summary_path, competition=competition)
        for r in rows
    ]

    messages: List[str] = []
    current = header
    for block in blocks:
        candidate = f"{current}\n\n{block}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current != header:
                messages.append(current)
                current = f"{header}\n\n{block}"
            else:
                messages.append(candidate[:max_chars])
                current = header
    if current != header:
        messages.append(current)
    return messages


def _load_notified_result_ids(path: Path = NOTIFIED_RESULTS_PATH) -> set[int]:
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {int(x) for x in (data.get("notified_match_ids") or [])}
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return set()


def _save_notified_result_ids(match_ids: set[int], path: Path = NOTIFIED_RESULTS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "notified_match_ids": sorted(int(mid) for mid in match_ids),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _load_league_state(path: Path = NOTIFIED_LEAGUE_PATH) -> Dict[str, set[int]]:
    """Match ids already notified for the national leagues: ``{"prematch": {...}, "results": {...}}``."""
    state: Dict[str, set[int]] = {"prematch": set(), "results": set()}
    if not path.exists():
        return state
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for kind in state:
            state[kind] = {int(x) for x in (data.get(f"{kind}_match_ids") or [])}
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass
    return state


def _read_league_file(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_league_state(state: Dict[str, set[int]], path: Path = NOTIFIED_LEAGUE_PATH) -> None:
    payload = _read_league_file(path)  # keeps the weekly record
    payload.update({"updated_at_utc": datetime.now(timezone.utc).isoformat(),
                    **{f"{kind}_match_ids": sorted(int(m) for m in ids) for kind, ids in state.items()}})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _weekly_due(competition: str, path: Path = NOTIFIED_LEAGUE_PATH, now_utc: Optional[datetime] = None) -> Optional[str]:
    """The ISO week to report when a league's weekly summary is due (Tuesday or later, once per week), else None."""
    now = now_utc or datetime.now(timezone.utc)
    year, week, weekday = now.isocalendar()
    label = f"{year}-W{week:02d}"
    if weekday < 2 or (_read_league_file(path).get("weekly_sent") or {}).get(competition) == label:
        return None
    return label


def _mark_weekly_sent(competition: str, label: str, path: Path = NOTIFIED_LEAGUE_PATH) -> None:
    payload = _read_league_file(path)
    payload.setdefault("weekly_sent", {})[competition] = label
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _unnotified_upcoming_forecasts(log_path: Path, notified: set[int], now_utc: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Latest pre-kickoff forecast of every match that has not kicked off and was not notified yet."""
    now = now_utc or datetime.now(timezone.utc)
    rows = [r for mid, r in _latest_prematch_forecasts_by_match(log_path).items()
            if mid not in notified and (_parse_iso_utc(r.get("kickoff_utc")) or now) > now]
    return sorted(rows, key=lambda r: (_parse_iso_utc(r.get("kickoff_utc")) or now, str(r.get("match_id", ""))))


def _latest_prematch_forecasts_by_match(log_path: Path = FORECAST_LOG) -> Dict[int, Dict[str, Any]]:
    """Return the latest pre-kickoff forecast record per match_id from the append-only JSONL log."""
    if not log_path.exists():
        return {}
    by_match: Dict[int, Dict[str, Any]] = {}
    with log_path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            mid = row.get("match_id")
            if mid is None:
                continue
            try:
                mid_int = int(mid)
            except (TypeError, ValueError):
                continue
            made_at = _parse_iso_utc(row.get("prediction_made_at_utc"))
            ko = _parse_iso_utc(row.get("kickoff_utc"))
            if made_at is not None and ko is not None and made_at > ko:
                continue
            by_match[mid_int] = row
    return by_match


def _parse_match_dt_utc(match_date: Any, kickoff_label: Any) -> Optional[datetime]:
    """Parse PL match kickoff date from ``match_date`` (ISO) or ``kickoff_label`` (e.g. 'Thu 3 Dec 2026, 20:00 GMT')."""
    md = str(match_date or "").strip()
    if md:
        dt = _parse_iso_utc(md[:10])
        if dt is not None:
            return dt
    label = str(kickoff_label or "").strip()
    if not label:
        return None
    parts = label.split()
    if parts and parts[-1].upper() in {"GMT", "BST", "UTC"}:
        label = " ".join(parts[:-1])
    for fmt in ("%a %d %b %Y, %H:%M", "%a %d %b %Y", "%d %b %Y, %H:%M", "%d %b %Y"):
        try:
            return datetime.strptime(label, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _load_match_team_shots(
    match_ids: List[int],
    *,
    summary_path: Path = MATCHES_SUMMARY_PATH,
) -> Dict[int, Dict[str, Optional[int]]]:
    """Read per-team total shots and shots-on-target for specific completed matches from summary parquet."""
    if not match_ids or not summary_path.exists():
        return {}
    try:
        import pyarrow.parquet as pq

        wanted = [
            "match_id",
            "home_total_scoring_att",
            "away_total_scoring_att",
            "home_ontarget_scoring_att",
            "away_ontarget_scoring_att",
        ]
        schema_names = set(pq.read_schema(summary_path).names)
        cols = [c for c in wanted if c in schema_names]
        if not {"match_id", "home_total_scoring_att", "away_total_scoring_att"}.issubset(cols):
            return {}
        df = pq.read_table(summary_path, columns=cols, use_threads=False).to_pandas()
    except Exception:
        return {}

    target = {int(mid) for mid in match_ids}
    sub = df[df["match_id"].isin(target)]
    out: Dict[int, Dict[str, Optional[int]]] = {}
    for row in sub.itertuples(index=False):
        mid = int(row.match_id)

        def _to_int(val: Any) -> Optional[int]:
            if val is None or val != val:
                return None
            try:
                return int(round(float(val)))
            except (TypeError, ValueError):
                return None

        out[mid] = {
            "home_shots": _to_int(getattr(row, "home_total_scoring_att", None)),
            "away_shots": _to_int(getattr(row, "away_total_scoring_att", None)),
            "home_sot": _to_int(getattr(row, "home_ontarget_scoring_att", None)),
            "away_sot": _to_int(getattr(row, "away_ontarget_scoring_att", None)),
        }
    return out


def _load_recent_completed_matches(
    *,
    since_days: int = 3,
    db_path: Path = DB_PATH,
    notified_ids: Optional[set[int]] = None,
    now_utc: Optional[datetime] = None,
    competition_id: int = 39,
) -> List[Dict[str, Any]]:
    """Return recently completed matches of one competition from SQLite not yet in ``notified_ids``."""
    if not db_path.exists():
        return []
    now = now_utc or datetime.now(timezone.utc)
    cutoff_dt = now - timedelta(days=since_days)
    skip = notified_ids or set()

    try:
        with closing(sqlite3.connect(db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT match_id, season, match_date, kickoff_label, home_name, away_name, home_score, away_score,
                       total_shots, total_shots_ontarget, total_corners, home_won_corners, away_won_corners,
                       total_throws, home_total_throws, away_total_throws, total_fouls, total_cards, referee_name
                FROM matches
                WHERE competition_id = ?
                  AND status = 'COMPLETED'
                  AND home_score IS NOT NULL
                  AND away_score IS NOT NULL
                ORDER BY match_id ASC
                """,
                (competition_id,),
            ).fetchall()
    except sqlite3.Error:
        return []

    recent: List[Tuple[datetime, Dict[str, Any]]] = []
    for r in rows:
        mid = int(r["match_id"])
        if mid in skip:
            continue
        dt = _parse_match_dt_utc(r["match_date"], r["kickoff_label"])
        if dt is not None and dt >= cutoff_dt:
            recent.append((dt, dict(r)))
    recent.sort(key=lambda item: (item[0], int(item[1]["match_id"])))
    return [item[1] for item in recent]


def _format_single_result_block(
    match: Dict[str, Any],
    forecast: Optional[Dict[str, Any]],
    team_shots: Optional[Dict[str, Optional[int]]] = None,
) -> str:
    home = html.escape(str(match.get("home_name") or "Ev"))
    away = html.escape(str(match.get("away_name") or "Dep"))
    hg = int(round(float(match["home_score"])))
    ag = int(round(float(match["away_score"])))
    actual_code = "1" if hg > ag else ("2" if ag > hg else "X")
    total_goals = hg + ag
    btts_hit = hg > 0 and ag > 0

    lines = [f"<b>{home} {hg} - {ag} {away}</b> [MS]"]

    if forecast and len(forecast.get("probabilities") or []) == 3:
        probs = [float(p) * 100.0 for p in forecast["probabilities"]]
        codes = [("1", probs[0]), ("X", probs[1]), ("2", probs[2])]
        pick_code, pick_pct = max(codes, key=lambda item: item[1])
        verdict = "Dogru" if pick_code == actual_code else "Yanlis"
        xi_note = (" (Resmi 11)" if forecast.get("lineup_confirmed") else " (Tahmini 11)") if "lineup_confirmed" in forecast else ""
        lines.append(
            f"- Model 1X2{xi_note}: Ev %{probs[0]:.1f} | Ber %{probs[1]:.1f} | Dep %{probs[2]:.1f} "
            f"-> Tahmin: <b>{pick_code} ({verdict})</b>"
        )

        goal_markets = forecast.get("goal_markets") or {}
        goal_evals: List[str] = []
        o25 = (goal_markets.get("over_2.5") or {}).get("probability")
        if o25 is not None:
            o25_pct = float(o25) * 100.0
            o25_pred = o25_pct >= 50.0
            o25_ok = o25_pred == (total_goals >= 3)
            label = "2.5 Ust" if o25_pred else "2.5 Alt"
            shown_pct = o25_pct if o25_pred else (100.0 - o25_pct)
            goal_evals.append(f"{label} %{shown_pct:.1f} ({'Dogru' if o25_ok else 'Yanlis'})")
        btts_p = (goal_markets.get("btts") or {}).get("probability")
        if btts_p is not None:
            btts_pct = float(btts_p) * 100.0
            btts_pred = btts_pct >= 50.0
            btts_ok = btts_pred == btts_hit
            label = "KG Var" if btts_pred else "KG Yok"
            shown_pct = btts_pct if btts_pred else (100.0 - btts_pct)
            goal_evals.append(f"{label} %{shown_pct:.1f} ({'Dogru' if btts_ok else 'Yanlis'})")
        if goal_evals:
            lines.append(f"- Goller: {' | '.join(goal_evals)}")
    else:
        lines.append("- Model tahmini: bu mac icin oncesi kayit bulunmadi")

    if team_shots and team_shots.get("home_shots") is not None and team_shots.get("away_shots") is not None:
        h_s, a_s = team_shots["home_shots"], team_shots["away_shots"]
        h_sot, a_sot = team_shots.get("home_sot"), team_shots.get("away_sot")
        if h_sot is not None and a_sot is not None:
            lines.append(f"- Sut: {h_s} ({h_sot} isabet) - {a_s} ({a_sot} isabet)")
        else:
            lines.append(f"- Sut: {h_s} - {a_s}")
    elif match.get("total_shots") is not None:
        shots_str = f"Sut {int(round(float(match['total_shots'])))}"
        if match.get("total_shots_ontarget") is not None:
            shots_str += f" ({int(round(float(match['total_shots_ontarget'])))} isabet)"
        lines.append(f"- {shots_str}")

    stat_parts: List[str] = []
    if match.get("home_won_corners") is not None and match.get("away_won_corners") is not None:
        stat_parts.append(
            f"Korner {int(round(float(match['home_won_corners'])))}-{int(round(float(match['away_won_corners'])))}"
        )
    elif match.get("total_corners") is not None:
        stat_parts.append(f"Korner {int(round(float(match['total_corners'])))}")

    if match.get("home_total_throws") is not None and match.get("away_total_throws") is not None:
        stat_parts.append(
            f"Tac {int(round(float(match['home_total_throws'])))}-{int(round(float(match['away_total_throws'])))}"
        )
    elif match.get("total_throws") is not None:
        stat_parts.append(f"Tac {int(round(float(match['total_throws'])))}")

    if match.get("total_fouls") is not None:
        stat_parts.append(f"Faul {int(round(float(match['total_fouls'])))}")
    if match.get("total_cards") is not None:
        stat_parts.append(f"Kart {int(round(float(match['total_cards'])))}")
    if stat_parts:
        lines.append(f"- Mac Verisi: {' | '.join(stat_parts)}")

    return "\n".join(lines)


def format_result_messages(
    matches: List[Dict[str, Any]],
    forecasts_by_match: Dict[int, Dict[str, Any]],
    *,
    max_chars: int = TELEGRAM_MAX_CHARS,
    summary_path: Path = MATCHES_SUMMARY_PATH,
    competition: str = PREMIER_LEAGUE,
) -> List[str]:
    """Format one or more Telegram HTML messages for newly completed matches of one competition."""
    if not matches:
        return []
    shots_by_match = _load_match_team_shots([int(m["match_id"]) for m in matches], summary_path=summary_path) if competition == PREMIER_LEAGUE else {}
    header = f"<b>{competition_info(competition)[1]} Mac Sonuclari ({len(matches)} mac)</b>"
    blocks = [
        _format_single_result_block(
            m,
            forecasts_by_match.get(int(m["match_id"])),
            shots_by_match.get(int(m["match_id"])),
        )
        for m in matches
    ]

    messages: List[str] = []
    current = header
    for block in blocks:
        candidate = f"{current}\n\n{block}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current != header:
                messages.append(current)
                current = f"{header}\n\n{block}"
            else:
                messages.append(candidate[:max_chars])
                current = header
    if current != header:
        messages.append(current)
    return messages


def format_weekly_message(
    scorecard_path: Path = SCORECARD_PATH,
    *,
    retrained: Optional[bool] = False,
    competition: str = PREMIER_LEAGUE,
) -> str:
    """Format a compact weekly scorecard & retrain status message (``retrained=None``: no retrain line, the leagues are not retrained weekly)."""
    lines = [f"<b>{competition_info(competition)[1]} Haftalik Ozet</b>"]
    if retrained is not None:
        retrain_note = "Modeller yeni maclarla yeniden egitildi." if retrained else "Yeni tamamlanan mac olmadigi icin model korundu."
        lines.append(f"- Durum: {retrain_note}")

    if not scorecard_path.exists():
        lines.append("- Prospektif skor karti henuz olusturulmadi.")
        return "\n".join(lines)

    try:
        data = json.loads(scorecard_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        lines.append("- Prospektif skor karti okunamadi.")
        return "\n".join(lines)

    groups = data.get("groups") or []
    if not groups:
        lines.append("- Henuz skorlanmis prospektif mac yok.")
        return "\n".join(lines)

    # Report the most recent / active artifact group (last entry) plus total scored across groups
    latest = groups[-1]
    sha_short = str(latest.get("artifact_sha256") or "?")[:8]
    matches = latest.get("matches", 0)
    acc = latest.get("accuracy")
    ll = latest.get("log_loss")
    brier = latest.get("multiclass_brier")
    rps = latest.get("rps")

    lines.append(f"- Aktif model (<code>{sha_short}</code>): <b>{matches}</b> skorlanan mac")
    metrics = []
    if acc is not None:
        metrics.append(f"Isabet %{float(acc) * 100.0:.1f}")
    if ll is not None:
        metrics.append(f"LogLoss {float(ll):.4f}")
    if brier is not None:
        metrics.append(f"Brier {float(brier):.4f}")
    if rps is not None:
        metrics.append(f"RPS {float(rps):.4f}")
    if metrics:
        lines.append(f"- 1X2: {' | '.join(metrics)}")

    return "\n".join(lines)


def send_telegram_message(
    text: str,
    *,
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    post: Callable[..., Any] = requests.post,
    timeout: float = 15.0,
) -> bool:
    """Send one HTML message via Telegram Bot API. Never logs the bot token."""
    token = (bot_token if bot_token is not None else os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    chat = (chat_id if chat_id is not None else os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not chat:
        print("Telegram credentials not configured; skipping notification.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        resp = post(url, json=payload, timeout=timeout)
    except Exception as exc:
        print(f"Telegram request failed: {type(exc).__name__}")
        return False

    if getattr(resp, "status_code", 0) != 200:
        print(f"Telegram API returned HTTP {getattr(resp, 'status_code', '?')}")
        return False
    return True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Send Premier League and national-league model notifications to Telegram.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_pre = sub.add_parser("prematch", help="Notify about newly logged pre-match forecasts.")
    p_pre.add_argument("--since-minutes", type=float, default=15.0, help="Lookback window in minutes for new log entries.")
    p_pre.add_argument("--log-path", type=Path, default=FORECAST_LOG, help="Override forecast log path.")

    p_res = sub.add_parser("results", help="Notify about newly completed matches and forecast accuracy.")
    p_res.add_argument("--since-days", type=int, default=3, help="Lookback window in days for newly completed matches.")
    p_res.add_argument("--log-path", type=Path, default=FORECAST_LOG, help="Override forecast log path.")
    p_res.add_argument("--db-path", type=Path, default=DB_PATH, help="Override SQLite database path.")
    p_res.add_argument("--state-path", type=Path, default=NOTIFIED_RESULTS_PATH, help="Override notified match IDs JSON.")

    p_week = sub.add_parser("weekly", help="Send weekly scorecard and retrain summary.")
    p_week.add_argument("--retrained", type=str, default="false", help="Whether models were retrained (true/false).")
    p_week.add_argument("--scorecard-path", type=Path, default=SCORECARD_PATH, help="Override scorecard JSON path.")

    p_pre.add_argument("--league-state-path", type=Path, default=NOTIFIED_LEAGUE_PATH, help="Override the national-league notified ids JSON.")
    p_res.add_argument("--league-state-path", type=Path, default=NOTIFIED_LEAGUE_PATH, help="Override the national-league notified ids JSON.")
    p_week.add_argument("--league-state-path", type=Path, default=NOTIFIED_LEAGUE_PATH, help="Override the national-league notified ids JSON.")
    for command in (p_pre, p_res, p_week):
        command.add_argument("--competition", default=PREMIER_LEAGUE, help="competition key (default: premier_league)")

    sub.add_parser("test", help="Send a test connectivity message to Telegram.")

    args = parser.parse_args(argv)
    if args.command != "test" and args.competition != PREMIER_LEAGUE:
        return _league_command(args)

    if args.command == "test":
        ok = send_telegram_message("<b>Premier League Model Engine</b>\nTelegram bildirim baglantisi aktif.")
        print("Test message sent." if ok else "Test message not sent.")
        return 0

    if args.command == "prematch":
        rows = _read_recent_forecasts(args.log_path, since_minutes=args.since_minutes)
        messages = format_prematch_messages(rows)
        if not messages:
            print("No fresh pre-match forecasts to notify.")
            return 0
        sent = sum(1 for msg in messages if send_telegram_message(msg))
        print(f"Sent {sent}/{len(messages)} Telegram pre-match message(s) for {len(rows)} match(es).")
        return 0

    if args.command == "results":
        notified_ids = _load_notified_result_ids(args.state_path)
        matches = _load_recent_completed_matches(
            since_days=args.since_days,
            db_path=args.db_path,
            notified_ids=notified_ids,
        )
        if not matches:
            print("No new completed matches to notify.")
            return 0
        forecasts = _latest_prematch_forecasts_by_match(args.log_path)
        messages = format_result_messages(matches, forecasts)
        sent = sum(1 for msg in messages if send_telegram_message(msg))
        print(f"Sent {sent}/{len(messages)} Telegram result message(s) for {len(matches)} match(es).")
        if sent == len(messages) and sent > 0:
            notified_ids.update(int(m["match_id"]) for m in matches)
            _save_notified_result_ids(notified_ids, args.state_path)
        return 0

    if args.command == "weekly":
        retrained = str(args.retrained).strip().lower() in {"1", "true", "yes"}
        msg = format_weekly_message(args.scorecard_path, retrained=retrained)
        ok = send_telegram_message(msg)
        print("Weekly Telegram summary sent." if ok else "Weekly Telegram summary not sent.")
        return 0

    return 0


def _league_command(args: argparse.Namespace) -> int:
    """prematch / results / weekly of a national league: its own log and scorecard, each match notified once."""
    from src.analytics.prospective_1x2_benchmark import targets

    target = targets(args.competition)
    log_path = getattr(args, "log_path", FORECAST_LOG)
    log_path = target.forecast_log if log_path == FORECAST_LOG else log_path
    if args.command == "weekly":  # called on every Pages run; sends once per ISO week, from Tuesday on
        week = _weekly_due(args.competition, args.league_state_path)
        if week is None:
            print("Weekly summary not due (sent this week or before Tuesday).")
            return 0
        scorecard = args.scorecard_path if args.scorecard_path != SCORECARD_PATH else target.scorecard
        ok = send_telegram_message(format_weekly_message(scorecard, retrained=None, competition=args.competition))
        print("Weekly Telegram summary sent." if ok else "Weekly Telegram summary not sent.")
        if ok:
            _mark_weekly_sent(args.competition, week, args.league_state_path)
        return 0
    state = _load_league_state(args.league_state_path)
    if args.command == "prematch":
        rows = _unnotified_upcoming_forecasts(log_path, state["prematch"])
        messages = format_prematch_messages(rows, competition=args.competition)
        if not messages:
            print("No fresh pre-match forecasts to notify.")
            return 0
        sent = sum(1 for msg in messages if send_telegram_message(msg))
        print(f"Sent {sent}/{len(messages)} Telegram pre-match message(s) for {len(rows)} match(es).")
        if sent == len(messages):
            state["prematch"].update(int(r["match_id"]) for r in rows)
            _save_league_state(state, args.league_state_path)
        return 0
    forecasts = _latest_prematch_forecasts_by_match(log_path)
    matches = [m for m in _load_recent_completed_matches(since_days=args.since_days, db_path=args.db_path, notified_ids=state["results"],
                                                         competition_id=competition_info(args.competition)[0])
               if int(m["match_id"]) in forecasts]  # forecasts started with the model: a match without one is not reported
    if not matches:
        print("No new completed matches to notify.")
        return 0
    messages = format_result_messages(matches, forecasts, competition=args.competition)
    sent = sum(1 for msg in messages if send_telegram_message(msg))
    print(f"Sent {sent}/{len(messages)} Telegram result message(s) for {len(matches)} match(es).")
    if sent == len(messages) and sent > 0:
        state["results"].update(int(m["match_id"]) for m in matches)
        _save_league_state(state, args.league_state_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
