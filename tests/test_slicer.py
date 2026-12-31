"""Tests for the monthly slicer: no row lost, lines unchanged, safe re-run."""

from __future__ import annotations

import gzip
import json

from src.pipeline.ingest import manifest, slicer

LINES = [
    {"user_id": "u1", "parent_asin": "A", "rating": 5.0, "timestamp": 1577836800000},  # 2020-01-01
    {"user_id": "u2", "parent_asin": "A", "rating": 4.0, "timestamp": 1580515199999},  # 2020-01-31
    {"user_id": "u3", "parent_asin": "B", "rating": 3.0, "timestamp": 1580515200000},  # 2020-02-01
    {"user_id": "u4", "parent_asin": "B", "rating": 2.0, "timestamp": None},
    {"user_id": "u5", "parent_asin": "C", "rating": 1.0},  # no timestamp key
]


def _make_source(tmp_path):
    raw_dir = tmp_path / "raw" / "category=Test"
    raw_dir.mkdir(parents=True)
    src = raw_dir / "Test.jsonl.gz"
    with gzip.open(src, "wt", encoding="utf-8") as f:
        for row in LINES:
            f.write(json.dumps(row) + "\n")
    entry = manifest.FileEntry(
        file_name=src.name,
        source_url="test",
        size_bytes=src.stat().st_size,
        sha256=manifest.sha256_of(src),
        downloaded_at="2020-01-01T00:00:00+00:00",
    )
    manifest.save(raw_dir, {src.name: entry})
    return src


def _read_batch(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_month_boundaries_utc():
    assert slicer.month_of(b'{"timestamp": 1580515199999}') == "2020-01"  # last ms of January
    assert slicer.month_of(b'{"timestamp": 1580515200000}') == "2020-02"  # first ms of February
    assert slicer.month_of(b'{"timestamp": null}') == "unknown"
    assert slicer.month_of(b"{}") == "unknown"
    assert slicer.month_of(b"not json") == "unknown"


def test_no_row_lost_and_lines_unchanged(tmp_path):
    _make_source(tmp_path)
    summary = slicer.run("Test", tmp_path)
    counts = {m: b["rows"] for m, b in summary["batches"].items()}
    assert counts == {"2020-01": 2, "2020-02": 1, "unknown": 2}
    assert summary["total_rows"] == len(LINES) == sum(counts.values())

    out = tmp_path / "landing" / "category=Test"
    assert _read_batch(out / "batch=2020-01" / "reviews.jsonl.gz") == LINES[:2]
    assert _read_batch(out / "batch=2020-02" / "reviews.jsonl.gz") == [LINES[2]]
    assert _read_batch(out / "batch=unknown" / "reviews.jsonl.gz") == LINES[3:]


def test_rerun_is_skipped_and_changes_nothing(tmp_path):
    _make_source(tmp_path)
    first = slicer.run("Test", tmp_path)
    out = tmp_path / "landing" / "category=Test"
    before = {p.name: p.stat().st_mtime_ns for p in out.rglob("*.gz")}
    second = slicer.run("Test", tmp_path)
    after = {p.name: p.stat().st_mtime_ns for p in out.rglob("*.gz")}
    assert second["sliced_at"] == first["sliced_at"]
    assert before == after


def test_batch_checksums_are_deterministic(tmp_path):
    """Same input gives byte-identical batches (gzip mtime fixed), so re-uploads can be compared."""
    src = _make_source(tmp_path)
    a = slicer.slice_file(src, tmp_path / "a", "x")
    b = slicer.slice_file(src, tmp_path / "b", "x")
    assert {m: v["sha256"] for m, v in a["batches"].items()} == {
        m: v["sha256"] for m, v in b["batches"].items()
    }
