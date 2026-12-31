"""Bronze layer: raw JSONL from the landing Volume into Delta tables, nothing dropped.

Design:
- Explicit schemas (no inference), so a changed source cannot silently change column types.
- PERMISSIVE mode with a corrupt-record column: a line that is not valid JSON or does not fit
  the schema is kept, with its original text in `_corrupt_record`. No line is ever lost.
- Audit columns: source_file, ingested_at, category, batch_month (reviews only).
- Idempotent load: the target rows are replaced with `replaceWhere` on
  (category [, batch_month]), so re-running a batch or a category never duplicates rows.
- Only DataFrame / Delta APIs that work both on a local Spark session and on Databricks.
"""

from __future__ import annotations

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    ArrayType,
    BooleanType,
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
)

CORRUPT = "_corrupt_record"

REVIEW_IMAGE = StructType(
    [
        StructField("small_image_url", StringType()),
        StructField("medium_image_url", StringType()),
        StructField("large_image_url", StringType()),
        StructField("attachment_type", StringType()),
    ]
)

REVIEWS_SCHEMA = StructType(
    [
        StructField("rating", DoubleType()),
        StructField("title", StringType()),
        StructField("text", StringType()),
        StructField("images", ArrayType(REVIEW_IMAGE)),
        StructField("asin", StringType()),
        StructField("parent_asin", StringType()),
        StructField("user_id", StringType()),
        StructField("timestamp", LongType()),
        StructField("helpful_vote", LongType()),
        StructField("verified_purchase", BooleanType()),
        StructField("category", StringType()),
        StructField(CORRUPT, StringType()),
    ]
)

META_IMAGE = StructType(
    [
        StructField("thumb", StringType()),
        StructField("large", StringType()),
        StructField("variant", StringType()),
        StructField("hi_res", StringType()),
    ]
)
META_VIDEO = StructType(
    [
        StructField("title", StringType()),
        StructField("url", StringType()),
        StructField("user_id", StringType()),
    ]
)

# `details` has arbitrary keys per product, so it is kept as the raw JSON text.
# `bought_together` is always null in this dataset and is kept as a string.
META_SCHEMA = StructType(
    [
        StructField("main_category", StringType()),
        StructField("title", StringType()),
        StructField("average_rating", DoubleType()),
        StructField("rating_number", LongType()),
        StructField("features", ArrayType(StringType())),
        StructField("description", ArrayType(StringType())),
        StructField("price", DoubleType()),
        StructField("images", ArrayType(META_IMAGE)),
        StructField("videos", ArrayType(META_VIDEO)),
        StructField("store", StringType()),
        StructField("categories", ArrayType(StringType())),
        StructField("details", StringType()),
        StructField("parent_asin", StringType()),
        StructField("bought_together", StringType()),
        StructField("category", StringType()),
        StructField(CORRUPT, StringType()),
    ]
)


def read_raw(spark: SparkSession, path: str, schema: StructType) -> DataFrame:
    return (
        spark.read.schema(schema)
        .option("mode", "PERMISSIVE")
        .option("columnNameOfCorruptRecord", CORRUPT)
        .json(path)
    )


def add_audit_columns(df: DataFrame, category: str, with_batch: bool) -> DataFrame:
    """Add lineage columns. The raw `category` field is kept as `category_in_file`."""
    out = (
        df.withColumnRenamed("category", "category_in_file")
        .withColumn("source_file", F.col("_metadata.file_path"))
        .withColumn("ingested_at", F.current_timestamp())
        .withColumn("category", F.lit(category))
    )
    if with_batch:
        out = out.withColumn(
            "batch_month", F.regexp_extract("source_file", r"batch=(\d{4}-\d{2}|unknown)", 1)
        )
    return out


def reviews_path(volume_root: str, category: str, batch_month: str | None) -> str:
    batch = f"batch={batch_month}" if batch_month else "batch=*"
    return f"{volume_root}/category={category}/reviews/{batch}/reviews.jsonl.gz"


def meta_path(volume_root: str, category: str) -> str:
    return f"{volume_root}/category={category}/meta/meta_{category}.jsonl.gz"


def _replace_where(df: DataFrame, table: str, predicate: str) -> None:
    spark = df.sparkSession
    if spark.catalog.tableExists(table):
        (
            df.write.format("delta")
            .mode("overwrite")
            .option("replaceWhere", predicate)
            .saveAsTable(table)
        )
    else:
        df.write.format("delta").mode("overwrite").saveAsTable(table)


def _table_counts(
    spark: SparkSession, table: str, predicate: str, read_rows: int
) -> dict[str, int]:
    row = (
        spark.table(table)
        .where(predicate)
        .agg(
            F.count(F.lit(1)).alias("table_rows"),
            F.sum(F.when(F.col(CORRUPT).isNotNull(), 1).otherwise(0)).alias("corrupt_rows"),
        )
        .collect()[0]
    )
    return {
        "read_rows": read_rows,
        "corrupt_rows": int(row["corrupt_rows"] or 0),
        "table_rows": int(row["table_rows"]),
    }


def load_reviews(
    spark: SparkSession,
    volume_root: str,
    category: str,
    table: str,
    batch_month: str | None = None,
) -> dict[str, int]:
    """Load one batch (or all batches) of a category. Returns row counts for verification."""
    df = add_audit_columns(
        read_raw(spark, reviews_path(volume_root, category, batch_month), REVIEWS_SCHEMA),
        category,
        with_batch=True,
    )
    # No .cache(): it is not supported on serverless compute. The source is read once to count
    # and once to write; corrupt rows are counted from the written table.
    read_rows = df.count()

    predicate = f"category = '{category}'"
    if batch_month:
        predicate += f" AND batch_month = '{batch_month}'"
    _replace_where(df, table, predicate)
    return _table_counts(spark, table, predicate, read_rows)


def load_meta(spark: SparkSession, volume_root: str, category: str, table: str) -> dict[str, int]:
    # `details` is an object in the file; read it as a string holding the raw JSON.
    df = add_audit_columns(
        read_raw(spark, meta_path(volume_root, category), META_SCHEMA), category, with_batch=False
    )
    read_rows = df.count()
    predicate = f"category = '{category}'"
    _replace_where(df, table, predicate)
    return _table_counts(spark, table, predicate, read_rows)
