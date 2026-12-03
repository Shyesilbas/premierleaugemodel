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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

from src.config import PROCESSED_DIR, REPORTS_DIR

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


def _format_single_match_block(row: Dict[str, Any]) -> str:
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

    return "\n".join(lines)


def format_prematch_messages(rows: List[Dict[str, Any]], *, max_chars: int = TELEGRAM_MAX_CHARS) -> List[str]:
    """Format one or more Telegram HTML messages from newly logged pre-match forecasts."""
    if not rows:
        return []
    header = f"<b>Premier League Mac Oncesi Tahminleri ({len(rows)} mac)</b>"
    blocks = [_format_single_match_block(r) for r in rows]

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
