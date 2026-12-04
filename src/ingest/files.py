"""File helpers shared by the ingest, processing, analytics, and API modules."""

import gzip
import json
from pathlib import Path
from typing import Any, List, Optional, Union


def atomic_write_json(path: Path, payload: Any, *, compress: bool = False) -> None:
    """Write JSON (plain or gzip when compress=True / .gz suffix) atomically via a temp file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    use_gz = compress or path.suffix == ".gz"
    temp_path = path.with_name(path.name + ".tmp")
    if use_gz:
        with gzip.open(temp_path, "wt", encoding="utf-8", compresslevel=6) as stream:
            json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
    else:
        with temp_path.open("w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
    temp_path.replace(path)


def read_json_file(path: Path) -> Any:
    """Read a JSON file transparently whether stored as plain .json or gzipped .json.gz."""
    target = path
    if not target.exists() and target.suffix != ".gz":
        gz_candidate = target.with_name(target.name + ".gz")
        if gz_candidate.exists():
            target = gz_candidate
    if target.suffix == ".gz":
        with gzip.open(target, "rt", encoding="utf-8") as stream:
            return json.load(stream)
    with target.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def resolve_match_file(matches_dir: Path, match_id: Union[int, str], kind: str) -> Optional[Path]:
    """Return the existing path for ``{match_id}_{kind}.json`` or ``.json.gz`` (preferring .json)."""
    plain = matches_dir / f"{match_id}_{kind}.json"
    if plain.exists():
        return plain
    gz = matches_dir / f"{match_id}_{kind}.json.gz"
    if gz.exists():
        return gz
    return None


def iter_match_files(matches_dir: Path, kind: str) -> List[Path]:
    """Return all ``*_{kind}.json`` and ``*_{kind}.json.gz`` files, deduplicated by match prefix."""
    if not matches_dir.exists():
        return []
    by_prefix: dict[str, Path] = {}
    gz_suffix = f"_{kind}.json.gz"
    plain_suffix = f"_{kind}.json"
    for p in matches_dir.glob(f"*_{kind}.json.gz"):
        prefix = p.name[: -len(gz_suffix)]
        by_prefix[prefix] = p
    for p in matches_dir.glob(f"*_{kind}.json"):
        prefix = p.name[: -len(plain_suffix)]
        by_prefix[prefix] = p
    return [by_prefix[k] for k in sorted(by_prefix)]


def match_id_from_filename(path: Path, kind: str) -> int:
    """Extract integer match_id from ``{match_id}_{kind}.json`` or ``.json.gz``."""
    name = path.name
    for suffix in (f"_{kind}.json.gz", f"_{kind}.json"):
        if name.endswith(suffix):
            return int(name[: -len(suffix)])
    return int(name.split("_")[0])
