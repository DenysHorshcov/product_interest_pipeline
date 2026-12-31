"""Databricks job entrypoint for the Bronze layer.

Usage (job parameters):  --category Appliances [--batch-month 2021-03] --code-root <path>

It loads reviews (all batches, or one) and the metadata snapshot of a category into Delta
tables and fails if row counts do not match the source:
  - reviews read from the Volume must equal the count in the manifest (full load) or in
    batches.json (single batch);
  - metadata read must equal the manifest row count;
  - the table must hold exactly the rows that were read for that scope.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Databricks runs the file through exec() (no __file__), so the bundle passes the folder with
# the synced code as --code-root. Locally it defaults to the repository root.
_pre = argparse.ArgumentParser(add_help=False)
_pre.add_argument("--code-root", default=str(Path.cwd()))
sys.path.insert(0, _pre.parse_known_args()[0].code_root)

from pyspark.sql import SparkSession  # noqa: E402

from src.pipeline.spark import bronze  # noqa: E402

VOLUME_ROOT = "/Volumes/workspace/amazon/landing"
CATALOG = "workspace"
SCHEMA = "bronze"


def read_json_file(spark: SparkSession, path: str) -> dict:
    text = "".join(r[0] for r in spark.read.text(path, wholetext=True).collect())
    return json.loads(text)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", required=True)
    parser.add_argument("--batch-month", default="")
    parser.add_argument("--code-root", default="")
    args = parser.parse_args()
    category = args.category
    batch_month = args.batch_month.strip() or None

    spark = SparkSession.builder.getOrCreate()
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")

    cat_root = f"{VOLUME_ROOT}/category={category}"
    manifest = read_json_file(spark, f"{cat_root}/manifest.json")
    batches = read_json_file(spark, f"{cat_root}/reviews/batches.json")

    expected_reviews = (
        batches["batches"][batch_month]["rows"]
        if batch_month
        else manifest[f"{category}.jsonl.gz"]["row_count"]
    )
    expected_meta = manifest[f"meta_{category}.jsonl.gz"]["row_count"]

    reviews = bronze.load_reviews(
        spark, VOLUME_ROOT, category, f"{CATALOG}.{SCHEMA}.reviews", batch_month
    )
    print("reviews:", reviews, "expected:", expected_reviews)
    assert reviews["read_rows"] == expected_reviews, "reviews read != source row count"
    assert reviews["table_rows"] == expected_reviews, "reviews in table != source row count"

    if batch_month is None:
        meta = bronze.load_meta(spark, VOLUME_ROOT, category, f"{CATALOG}.{SCHEMA}.meta_items")
        print("meta:", meta, "expected:", expected_meta)
        assert meta["read_rows"] == expected_meta, "meta read != source row count"
        assert meta["table_rows"] == expected_meta, "meta in table != source row count"

    print("bronze OK")


if __name__ == "__main__":
    main()
