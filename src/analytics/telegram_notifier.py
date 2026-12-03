#!/usr/bin/env python3
"""Send pre-match forecast and weekly scorecard summaries to Telegram.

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
    try:
        details_path = matches_raw_dir / f"{int(match_id)}_details.json"
    except (TypeError, ValueError):
        return {}
    if not details_path.exists():
        return {}
    try:
        data = json.loads(details_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _load_referee_stats(
    match_id: Any,
    *,
    details: Optional[Dict[str, Any]] = None,
    db_path: Path = DB_PATH,
) -> Optional[Dict[str, Any]]:
    """Resolve main referee and compute PL career foul/card averages from SQLite."""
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
                WHERE competition_id = 39
                  AND status = 'COMPLETED'
                  AND LOWER(TRIM(COALESCE(referee_name, ''))) = LOWER(TRIM(?))
                """,
                (ref_name,),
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
) -> str:
    home = html.escape(str(row.get("home_name") or "Ev"))
    away = html.escape(str(row.get("away_name") or "Dep"))
    ko_label = _format_tsi(row.get("kickoff_utc"))
    xi_tag = "Resmi Ilk 11" if row.get("lineup_confirmed") else "Tahmini Kadro"

    probs = row.get("probabilities") or []
    if len(probs) == 3:
        p_h, p_d, p_a = (float(probs[0]) * 100.0, float(probs[1]) * 100.0, float(probs[2]) * 100.0)
        labels = [("1 (Ev)", p_h), ("X (Ber)", p_d), ("2 (Dep)", p_a)]
        fav_label, fav_pct = max(labels, key=lambda item: item[1])
        line_1x2 = f"1X2: Ev %{p_h:.1f} | Ber %{p_d:.1f} | Dep %{p_a:.1f} (Favori: {fav_label} %{fav_pct:.1f})"
    else:
        line_1x2 = "1X2: veri yok"

    lines = [
        f"<b>{home} vs {away}</b> [{xi_tag}]",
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

    shots = _load_team_shot_averages(row.get("home_id"), row.get("away_id"), row.get("season"), summary_path=summary_path)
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

    details = _load_match_details_json(row.get("match_id"), matches_raw_dir)
    ref = _load_referee_stats(row.get("match_id"), details=details, db_path=db_path)
    if ref and ref.get("name"):
        ref_name = html.escape(str(ref["name"]))
        ref_parts: List[str] = []
        if ref.get("matches"):
            ref_parts.append(f"{ref['matches']} PL maci")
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
    )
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
) -> List[str]:
    """Format one or more Telegram HTML messages from newly logged pre-match forecasts."""
    if not rows:
        return []
    header = f"<b>Premier League Mac Oncesi Tahminleri ({len(rows)} mac)</b>"
    blocks = [
        _format_single_match_block(r, matches_raw_dir=matches_raw_dir, db_path=db_path, summary_path=summary_path)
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


def format_weekly_message(
    scorecard_path: Path = SCORECARD_PATH,
    *,
    retrained: bool = False,
) -> str:
    """Format a compact weekly scorecard & retrain status message."""
    retrain_note = "Modeller yeni maclarla yeniden egitildi." if retrained else "Yeni tamamlanan mac olmadigi icin model korundu."
    lines = [
        "<b>Premier League Haftalik Ozet</b>",
        f"- Durum: {retrain_note}",
    ]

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
    parser = argparse.ArgumentParser(description="Send Premier League model notifications to Telegram.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_pre = sub.add_parser("prematch", help="Notify about newly logged pre-match forecasts.")
    p_pre.add_argument("--since-minutes", type=float, default=15.0, help="Lookback window in minutes for new log entries.")
    p_pre.add_argument("--log-path", type=Path, default=FORECAST_LOG, help="Override forecast log path.")

    p_week = sub.add_parser("weekly", help="Send weekly scorecard and retrain summary.")
    p_week.add_argument("--retrained", type=str, default="false", help="Whether models were retrained (true/false).")
    p_week.add_argument("--scorecard-path", type=Path, default=SCORECARD_PATH, help="Override scorecard JSON path.")

    sub.add_parser("test", help="Send a test connectivity message to Telegram.")

    args = parser.parse_args(argv)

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

    if args.command == "weekly":
        retrained = str(args.retrained).strip().lower() in {"1", "true", "yes"}
        msg = format_weekly_message(args.scorecard_path, retrained=retrained)
        ok = send_telegram_message(msg)
        print("Weekly Telegram summary sent." if ok else "Weekly Telegram summary not sent.")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
