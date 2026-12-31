"""Spark tests for the Bronze layer. Run in Docker (see docker/Dockerfile.spark):

    docker run --rm -v "<repo>:/work" pet-spark-tests pytest -m spark -q

They are skipped by default (marker `spark`) because Spark needs Linux + Java here.
"""

from __future__ import annotations

import gzip
import json

import pytest

pytest.importorskip("pyspark")
pytest.importorskip("delta")

from delta import configure_spark_with_delta_pip  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from src.pipeline.spark import bronze  # noqa: E402

pytestmark = pytest.mark.spark


@pytest.fixture(scope="module")
def spark(tmp_path_factory):
    warehouse = tmp_path_factory.mktemp("warehouse")
    builder = (
        SparkSession.builder.master("local[2]")
        .appName("bronze-tests")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog"
        )
        .config("spark.sql.warehouse.dir", str(warehouse))
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
    )
    session = configure_spark_with_delta_pip(builder).getOrCreate()
    yield session
    session.stop()


def _write_gz(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        for line in lines:
            f.write((line if isinstance(line, str) else json.dumps(line)) + "\n")


def review(user, asin, rating, ts):
    return {
        "rating": rating,
        "title": "t",
        "text": "x",
        "images": [],
        "asin": asin,
        "parent_asin": asin,
        "user_id": user,
        "timestamp": ts,
        "helpful_vote": 0,
        "verified_purchase": True,
        "category": "Test",
    }


@pytest.fixture()
def landing(tmp_path):
    """Two monthly batches; the second one contains two broken lines."""
    root = tmp_path / "landing"
    base = root / "category=Test" / "reviews"
    _write_gz(
        base / "batch=2020-01" / "reviews.jsonl.gz",
        [review("u1", "A", 5.0, 1577836800000), review("u2", "A", 4.0, 1577923200000)],
    )
    _write_gz(
        base / "batch=2020-02" / "reviews.jsonl.gz",
        [
            review("u3", "B", 3.0, 1580515200000),
            "this is not json",
            '{"rating": "abc", "parent_asin": "C", "user_id": "u4", "timestamp": 1580601600000}',
        ],
    )
    meta_line = {
        "main_category": "Tools",
        "title": "Item A",
        "average_rating": 4.5,
        "rating_number": 10,
        "features": ["f1"],
        "description": [],
        "price": None,
        "images": [{"thumb": "t", "large": "l", "variant": "MAIN", "hi_res": None}],
        "videos": [],
        "store": "S",
        "categories": [],
        "details": {"Brand": "X", "Weight": "1 pound"},
        "parent_asin": "A",
        "bought_together": None,
        "category": "Test",
    }
    _write_gz(root / "category=Test" / "meta" / "meta_Test.jsonl.gz", [meta_line])
    return str(root)


def test_every_line_is_kept_including_broken_ones(spark, landing):
    counts = bronze.load_reviews(spark, landing, "Test", "t_reviews_all")
    assert counts == {"read_rows": 5, "corrupt_rows": 2, "table_rows": 5}


def test_broken_lines_keep_their_raw_text(spark, landing):
    bronze.load_reviews(spark, landing, "Test", "t_reviews_raw")
    bad = spark.table("t_reviews_raw").where(F.col("_corrupt_record").isNotNull())
    texts = {r["_corrupt_record"] for r in bad.collect()}
    assert "this is not json" in texts
    assert any('"rating": "abc"' in t for t in texts)


def test_audit_columns_and_batch_from_path(spark, landing):
    bronze.load_reviews(spark, landing, "Test", "t_reviews_audit")
    df = spark.table("t_reviews_audit")
    for col in ("source_file", "ingested_at", "category", "batch_month", "category_in_file"):
        assert col in df.columns
    rows = {(r["batch_month"], r["user_id"]) for r in df.where("user_id IS NOT NULL").collect()}
    assert ("2020-01", "u1") in rows and ("2020-02", "u3") in rows
    assert df.where("category <> 'Test'").count() == 0
    assert df.where("source_file NOT LIKE '%reviews.jsonl.gz'").count() == 0


def test_rerun_does_not_duplicate(spark, landing):
    bronze.load_reviews(spark, landing, "Test", "t_reviews_rerun")
    again = bronze.load_reviews(spark, landing, "Test", "t_reviews_rerun")
    assert again["table_rows"] == 5
    assert spark.table("t_reviews_rerun").count() == 5


def test_reloading_one_batch_only_replaces_that_batch(spark, landing):
    bronze.load_reviews(spark, landing, "Test", "t_reviews_batch")
    one = bronze.load_reviews(spark, landing, "Test", "t_reviews_batch", batch_month="2020-02")
    assert one["read_rows"] == 3 and one["table_rows"] == 3
    per_batch = {
        r["batch_month"]: r["n"]
        for r in spark.table("t_reviews_batch")
        .groupBy("batch_month")
        .agg(F.count("*").alias("n"))
        .collect()
    }
    assert per_batch == {"2020-01": 2, "2020-02": 3}


def test_other_category_rows_are_untouched(spark, landing):
    bronze.load_reviews(spark, landing, "Test", "t_reviews_cat")
    spark.createDataFrame(
        [("Other", "2020-01")], "category string, batch_month string"
    ).write.format("delta").mode("append").option("mergeSchema", "true").saveAsTable(
        "t_reviews_cat"
    )
    bronze.load_reviews(spark, landing, "Test", "t_reviews_cat")
    assert spark.table("t_reviews_cat").where("category = 'Other'").count() == 1


def test_meta_is_loaded_with_details_as_json_text(spark, landing):
    counts = bronze.load_meta(spark, landing, "Test", "t_meta")
    assert counts == {"read_rows": 1, "corrupt_rows": 0, "table_rows": 1}
    row = spark.table("t_meta").collect()[0]
    assert json.loads(row["details"]) == {"Brand": "X", "Weight": "1 pound"}
    assert row["price"] is None and row["parent_asin"] == "A"
