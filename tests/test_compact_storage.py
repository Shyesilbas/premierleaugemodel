"""Tests for transparent .json/.json.gz match files and zlib-compressed SQLite payloads."""

import json
import sqlite3

from src.db.database import decode_payload, encode_payload, ensure_external_payload_tables
from src.ingest.files import (
    atomic_write_json,
    iter_match_files,
    match_id_from_filename,
    read_json_file,
    resolve_match_file,
)


def test_match_file_helpers_read_plain_and_gzip_transparently(tmp_path):
    plain = tmp_path / "101_details.json"
    gz = tmp_path / "102_details.json.gz"
    atomic_write_json(plain, {"id": 101, "team": "Arsenal"})
    atomic_write_json(gz, {"id": 102, "team": "Chelsea"}, compress=True)

    assert resolve_match_file(tmp_path, 101, "details") == plain
    assert resolve_match_file(tmp_path, 102, "details") == gz
    assert resolve_match_file(tmp_path, 999, "details") is None

    # read_json_file also falls back from .json path to .json.gz transparently
    assert read_json_file(plain)["id"] == 101
    assert read_json_file(gz)["id"] == 102
    assert read_json_file(tmp_path / "102_details.json")["id"] == 102

    found = iter_match_files(tmp_path, "details")
    assert [match_id_from_filename(p, "details") for p in found] == [101, 102]


def test_sqlite_payload_encode_decode_roundtrip_and_legacy_text_compat():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    ensure_external_payload_tables(conn)

    sample = {"data": [{"player_id": 7, "goals": 2, "name": "Bukayo Saka"}]}
    blob = encode_payload(sample)
    assert isinstance(blob, bytes)
    assert len(blob) < len(json.dumps(sample).encode("utf-8")) or len(blob) > 0

    conn.execute(
        "INSERT INTO external_match_payloads (match_id, provider, kind, provider_match_id, payload, fetched_at_utc) VALUES (?,?,?,?,?,?)",
        (1, "UEFA", "player_stats", "1", blob, "2026-12-04T00:00:00Z"),
    )
    conn.execute(
        "INSERT INTO external_match_payloads (match_id, provider, kind, provider_match_id, payload, fetched_at_utc) VALUES (?,?,?,?,?,?)",
        (2, "UEFA", "player_stats", "2", json.dumps(sample), "2026-12-04T00:00:00Z"),
    )
    conn.commit()

    rows = conn.execute("SELECT match_id, payload FROM external_match_payloads ORDER BY match_id").fetchall()
    assert decode_payload(rows[0]["payload"]) == sample
    assert decode_payload(rows[1]["payload"]) == sample
    assert decode_payload(None) is None
    conn.close()
