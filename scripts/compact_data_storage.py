#!/usr/bin/env python3
"""Lossless disk-space compaction for raw match JSON archives and SQLite payloads.

1. Compresses raw per-match JSON files under ``data/competitions/*/raw/**/matches/*.json``
   into compact ``.json.gz`` files (transparently supported by all readers).
2. Zlib-compresses plain-text rows in ``external_match_payloads.payload`` inside
   ``data/football.db`` and runs ``VACUUM`` to reclaim pages.

Usage:
    python3 scripts/compact_data_storage.py [--dry-run]
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import DATA_DIR, DB_PATH  # noqa: E402
from src.db.database import encode_payload, get_db  # noqa: E402


def _fmt_mb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def compact_raw_match_jsons(data_dir: Path, *, dry_run: bool = False) -> Tuple[int, int, int]:
    """Gzip-compress per-match JSON files under data/competitions/*/raw/**/matches/.

    Returns (files_compacted, bytes_before, bytes_after).
    """
    comp_root = data_dir / "competitions"
    if not comp_root.exists():
        return 0, 0, 0

    targets = [
        p
        for matches_dir in comp_root.glob("**/raw/**/matches")
        if matches_dir.is_dir()
        for p in sorted(matches_dir.glob("*.json"))
    ]
    # Also cover premier_league/raw/matches directly (glob **/raw/matches)
    seen = set(targets)
    for matches_dir in comp_root.glob("*/raw/matches"):
        if matches_dir.is_dir():
            for p in sorted(matches_dir.glob("*.json")):
                if p not in seen:
                    targets.append(p)
                    seen.add(p)

    compacted = 0
    bytes_before = 0
    bytes_after = 0

    for src in targets:
        orig_size = src.stat().st_size
        bytes_before += orig_size
        if dry_run:
            compacted += 1
            continue

        gz_path = src.with_name(src.name + ".gz")
        tmp_path = src.with_name(src.name + ".gz.tmp")
        try:
            with src.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as out:
                json.dump(payload, out, ensure_ascii=False, separators=(",", ":"))
            tmp_path.replace(gz_path)
            bytes_after += gz_path.stat().st_size
            src.unlink()
            compacted += 1
        except (OSError, json.JSONDecodeError) as exc:
            tmp_path.unlink(missing_ok=True)
            print(f"[WARN] Skipping {src}: {exc}")
            bytes_after += orig_size

    return compacted, bytes_before, bytes_after


def compact_sqlite_payloads(db_path: Path, *, dry_run: bool = False) -> Tuple[int, int, int]:
    """Zlib-compress plain-text rows in external_match_payloads and VACUUM the database."""
    if not db_path.exists():
        return 0, 0, 0

    size_before = db_path.stat().st_size
    conn = get_db(db_path)
    try:
        rows = conn.execute(
            "SELECT match_id, provider, kind, payload FROM external_match_payloads WHERE typeof(payload) = 'text'"
        ).fetchall()
        if dry_run:
            return len(rows), size_before, size_before

        updated = 0
        batch = []
        for row in rows:
            blob = encode_payload(row["payload"])
            batch.append((blob, row["match_id"], row["provider"], row["kind"]))
            if len(batch) >= 500:
                conn.executemany(
                    "UPDATE external_match_payloads SET payload = ? WHERE match_id = ? AND provider = ? AND kind = ?",
                    batch,
                )
                conn.commit()
                updated += len(batch)
                batch.clear()
        if batch:
            conn.executemany(
                "UPDATE external_match_payloads SET payload = ? WHERE match_id = ? AND provider = ? AND kind = ?",
                batch,
            )
            conn.commit()
            updated += len(batch)

        if updated > 0:
            conn.execute("VACUUM")
            conn.commit()
    finally:
        conn.close()

    size_after = db_path.stat().st_size
    return updated, size_before, size_after


def main() -> None:
    parser = argparse.ArgumentParser(description="Losslessly compact raw match JSON files and SQLite payloads.")
    parser.add_argument("--dry-run", action="store_true", help="Report what would be compacted without writing.")
    args = parser.parse_args()

    mode = "DRY-RUN" if args.dry_run else "COMPACT"
    print(f"=== Data Storage Compaction ({mode}) ===")

    n_files, raw_before, raw_after = compact_raw_match_jsons(DATA_DIR, dry_run=args.dry_run)
    if args.dry_run:
        print(f"Raw match JSONs : {n_files} file(s), currently {_fmt_mb(raw_before)}")
    else:
        print(
            f"Raw match JSONs : {n_files} file(s) | {_fmt_mb(raw_before)} -> {_fmt_mb(raw_after)} "
            f"(saved {_fmt_mb(max(0, raw_before - raw_after))})"
        )

    n_rows, db_before, db_after = compact_sqlite_payloads(DB_PATH, dry_run=args.dry_run)
    if args.dry_run:
        print(f"SQLite payloads : {n_rows} plain-text row(s), DB currently {_fmt_mb(db_before)}")
    else:
        print(
            f"SQLite payloads : {n_rows} row(s) compressed + VACUUM | {_fmt_mb(db_before)} -> {_fmt_mb(db_after)} "
            f"(saved {_fmt_mb(max(0, db_before - db_after))})"
        )


if __name__ == "__main__":
    main()
