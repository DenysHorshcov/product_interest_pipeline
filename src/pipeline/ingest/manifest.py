"""Manifest of downloaded raw files: source, size, checksum, load time.

One JSON file per category directory: data/raw/category=<name>/manifest.json
"""

from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

MANIFEST_NAME = "manifest.json"


@dataclass
class FileEntry:
    file_name: str
    source_url: str
    size_bytes: int
    sha256: str
    downloaded_at: str
    row_count: int | None = None


def sha256_of(path: Path, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def count_lines(path: Path) -> int:
    """Number of non-empty lines in a gzipped JSONL file (= number of records)."""
    n = 0
    with gzip.open(path, "rb") as f:
        for line in f:
            if line.strip():
                n += 1
    return n


def fill_row_counts(directory: Path, entries: dict[str, FileEntry]) -> bool:
    """Fill missing row_count values. Returns True if anything changed."""
    changed = False
    for entry in entries.values():
        if entry.row_count is None:
            entry.row_count = count_lines(directory / entry.file_name)
            changed = True
    return changed


def load(directory: Path) -> dict[str, FileEntry]:
    path = directory / MANIFEST_NAME
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {name: FileEntry(**entry) for name, entry in raw.items()}


def save(directory: Path, entries: dict[str, FileEntry]) -> None:
    path = directory / MANIFEST_NAME
    tmp = path.with_suffix(".json.tmp")
    payload = {name: asdict(e) for name, e in sorted(entries.items())}
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(path)


def is_valid(directory: Path, entry: FileEntry) -> bool:
    """A file is valid if it exists and matches the recorded size and checksum."""
    path = directory / entry.file_name
    if not path.exists() or path.stat().st_size != entry.size_bytes:
        return False
    return sha256_of(path) == entry.sha256
