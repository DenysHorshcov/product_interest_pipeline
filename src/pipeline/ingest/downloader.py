"""Download raw Amazon Reviews 2023 files for one category.

Safe to re-run: a file already listed in the manifest with a matching size and
sha256 is skipped. Downloads go to a .part file and are renamed only when complete.

Usage:
    python -m src.pipeline.ingest.downloader --category Appliances
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import requests

from src.pipeline.ingest import manifest

# Primary host is the one linked from amazon-reviews-2023.github.io (checked 2026-12-22).
# The Hugging Face card links datarepo.eng.ucsd.edu, which did not respond at that date.
HOSTS = [
    "https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw",
    "https://datarepo.eng.ucsd.edu/mcauley_group/data/amazon_2023/raw",
]

log = logging.getLogger("downloader")


def file_specs(category: str) -> list[tuple[str, str]]:
    """(relative path on host, local file name) for reviews and metadata."""
    return [
        (f"review_categories/{category}.jsonl.gz", f"{category}.jsonl.gz"),
        (f"meta_categories/meta_{category}.jsonl.gz", f"meta_{category}.jsonl.gz"),
    ]


def _download(url: str, dest: Path, timeout: int = 60) -> int:
    part = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        expected = int(r.headers.get("content-length", 0))
        written = 0
        with part.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
                written += len(chunk)
    if expected and written != expected:
        part.unlink(missing_ok=True)
        raise OSError(f"incomplete download: {written} of {expected} bytes")
    part.replace(dest)
    return written


def download_file(rel_path: str, dest: Path, retries: int = 3) -> str:
    """Try every host with retries. Returns the URL that succeeded."""
    last_error: Exception | None = None
    for host in HOSTS:
        url = f"{host}/{rel_path}"
        for attempt in range(1, retries + 1):
            try:
                log.info("GET %s (attempt %d)", url, attempt)
                size = _download(url, dest)
                log.info("saved %s (%d bytes)", dest.name, size)
                return url
            except (requests.RequestException, OSError) as e:
                last_error = e
                log.warning("failed: %s", e)
                time.sleep(2**attempt)
    raise RuntimeError(f"all hosts failed for {rel_path}") from last_error


def run(category: str, data_dir: Path) -> dict[str, manifest.FileEntry]:
    target = data_dir / "raw" / f"category={category}"
    target.mkdir(parents=True, exist_ok=True)
    entries = manifest.load(target)

    for rel_path, name in file_specs(category):
        if name in entries and manifest.is_valid(target, entries[name]):
            log.info("skipped %s: present and checksum matches", name)
            continue
        dest = target / name
        url = download_file(rel_path, dest)
        entries[name] = manifest.FileEntry(
            file_name=name,
            source_url=url,
            size_bytes=dest.stat().st_size,
            sha256=manifest.sha256_of(dest),
            downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        manifest.save(target, entries)
    if manifest.fill_row_counts(target, entries):
        manifest.save(target, entries)
    return entries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", required=True, help="e.g. Appliances")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(args.category, args.data_dir)


if __name__ == "__main__":
    main()
