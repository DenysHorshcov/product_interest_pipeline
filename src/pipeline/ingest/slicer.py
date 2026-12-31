"""Split the historical reviews file into monthly batches (simulated monthly delivery).

Raw lines are copied unchanged, only the target file depends on the review month (UTC).
Lines whose timestamp cannot be read go to batch=unknown, so no row is ever lost and
the sum of batch row counts equals the source row count.

Layout: <out>/category=<name>/batch=YYYY-MM/reviews.jsonl.gz  + batches.json (row counts,
sizes, sha256, source checksum). A re-run with the same source checksum is skipped.

Usage:
    python -m src.pipeline.ingest.slicer --category Appliances
"""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path

from src.pipeline.ingest import manifest

log = logging.getLogger("slicer")

BATCHES_NAME = "batches.json"
UNKNOWN = "unknown"


def month_of(line: bytes) -> str:
    """YYYY-MM (UTC) of the review timestamp (epoch ms), or 'unknown'."""
    try:
        ts = json.loads(line)["timestamp"]
        return datetime.fromtimestamp(int(ts) / 1000, tz=UTC).strftime("%Y-%m")
    except (ValueError, KeyError, TypeError, OverflowError, OSError):
        return UNKNOWN


def slice_file(src: Path, out_dir: Path, source_sha256: str) -> dict:
    """Write monthly batches for `src` into `out_dir`. Returns the batches summary."""
    tmp = out_dir.with_name(out_dir.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)

    writers: dict[str, gzip.GzipFile] = {}
    counts: dict[str, int] = {}
    total = 0
    try:
        with gzip.open(src, "rb") as f:
            for line in f:
                if not line.strip():
                    continue
                month = month_of(line)
                w = writers.get(month)
                if w is None:
                    d = tmp / f"batch={month}"
                    d.mkdir()
                    w = writers[month] = gzip.GzipFile(d / "reviews.jsonl.gz", "wb", 6, mtime=0)
                w.write(line if line.endswith(b"\n") else line + b"\n")
                counts[month] = counts.get(month, 0) + 1
                total += 1
    finally:
        for w in writers.values():
            w.close()

    batches = {}
    for month in sorted(counts):
        path = tmp / f"batch={month}" / "reviews.jsonl.gz"
        batches[month] = {
            "rows": counts[month],
            "size_bytes": path.stat().st_size,
            "sha256": manifest.sha256_of(path),
        }
    summary = {
        "source_file": src.name,
        "source_sha256": source_sha256,
        "total_rows": total,
        "sliced_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "batches": batches,
    }
    (tmp / BATCHES_NAME).write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if out_dir.exists():
        shutil.rmtree(out_dir)
    tmp.replace(out_dir)
    return summary


def run(category: str, data_dir: Path) -> dict:
    raw_dir = data_dir / "raw" / f"category={category}"
    src_name = f"{category}.jsonl.gz"
    entry = manifest.load(raw_dir).get(src_name)
    if entry is None or not manifest.is_valid(raw_dir, entry):
        raise SystemExit(f"{src_name} is missing or does not match the manifest; download first")

    out_dir = data_dir / "landing" / f"category={category}"
    existing = out_dir / BATCHES_NAME
    if existing.exists():
        prev = json.loads(existing.read_text(encoding="utf-8"))
        if prev.get("source_sha256") == entry.sha256:
            log.info("skipped: batches already built for this source checksum")
            return prev
    summary = slice_file(raw_dir / src_name, out_dir, entry.sha256)
    log.info("%d rows into %d batches", summary["total_rows"], len(summary["batches"]))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(args.category, args.data_dir)


if __name__ == "__main__":
    main()
