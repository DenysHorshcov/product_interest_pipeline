"""Upload sliced batches and metadata to the Databricks Unity Catalog Volume via the CLI.

Credentials come from the environment (DATABRICKS_HOST, DATABRICKS_TOKEN), optionally loaded
from a local .env file. Nothing secret is logged. Uploading uses --overwrite, so a re-run
replaces files with identical content and never creates duplicates.

Remote layout:
  /Volumes/workspace/amazon/landing/category=<name>/reviews/batch=YYYY-MM/reviews.jsonl.gz
  /Volumes/workspace/amazon/landing/category=<name>/reviews/batches.json
  /Volumes/workspace/amazon/landing/category=<name>/meta/meta_<name>.jsonl.gz

Usage:
    python -m src.pipeline.ingest.uploader --category Appliances
"""

from __future__ import annotations

import argparse
import glob
import logging
import os
import shutil
import subprocess
from pathlib import Path

log = logging.getLogger("uploader")

VOLUME_ROOT = "dbfs:/Volumes/workspace/amazon/landing"


def load_env(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def find_cli() -> str:
    found = shutil.which("databricks")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA", "")
    pattern = f"{local}/Microsoft/WinGet/Packages/Databricks.DatabricksCLI_*/databricks.exe"
    matches = glob.glob(pattern)
    if matches:
        return matches[0]
    raise SystemExit(
        "Databricks CLI not found; install it (winget install Databricks.DatabricksCLI)"
    )


def _cp(cli: str, src: Path, dest: str, recursive: bool = False) -> None:
    cmd = [cli, "fs", "cp", "--overwrite"]
    if recursive:
        cmd.append("-r")
    cmd += [str(src), dest]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        # stderr can mention the host; it never contains the token
        raise RuntimeError(f"upload failed for {src}: {result.stderr.strip()[:500]}")


def _mkdir(cli: str, dest: str) -> None:
    result = subprocess.run([cli, "fs", "mkdir", dest], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"mkdir failed for {dest}: {result.stderr.strip()[:500]}")


def run(category: str, data_dir: Path) -> None:
    load_env()
    for var in ("DATABRICKS_HOST", "DATABRICKS_TOKEN"):
        if not os.environ.get(var):
            raise SystemExit(f"{var} is not set (see .env.example)")
    cli = find_cli()

    batches = data_dir / "landing" / f"category={category}"
    meta = data_dir / "raw" / f"category={category}" / f"meta_{category}.jsonl.gz"
    if not (batches / "batches.json").exists():
        raise SystemExit("no batches found; run the slicer first")

    base = f"{VOLUME_ROOT}/category={category}"
    _mkdir(cli, f"{base}/meta")
    _mkdir(cli, f"{base}/reviews")
    log.info("uploading manifest and metadata")
    _cp(cli, meta.parent / "manifest.json", f"{base}/manifest.json")
    _cp(cli, meta, f"{base}/meta/{meta.name}")
    log.info("uploading review batches (this can take a while)")
    _cp(cli, batches, f"{base}/reviews", recursive=True)
    log.info("done")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(args.category, args.data_dir)


if __name__ == "__main__":
    main()
