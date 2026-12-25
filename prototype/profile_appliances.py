"""Step 1 data profile (go / no-go) for one category, using DuckDB directly on .jsonl.gz.

Prints measured numbers only. Usage:
    python prototype/profile_appliances.py [Appliances]
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

category = sys.argv[1] if len(sys.argv) > 1 else "Appliances"
base = Path("data/raw") / f"category={category}"
reviews = (base / f"{category}.jsonl.gz").as_posix()
meta = (base / f"meta_{category}.jsonl.gz").as_posix()

con = duckdb.connect()
con.execute("SET threads TO 4")
con.execute("SET TimeZone = 'UTC'")  # all date arithmetic in UTC


def q(title: str, sql: str) -> None:
    print(f"\n## {title}")
    print(con.execute(sql).fetchdf().to_string(index=False))


# Raw views with explicit columns; unknown columns stay out of the profile.
con.execute(f"""
CREATE VIEW r AS
SELECT * FROM read_json('{reviews}', format='newline_delimited', maximum_object_size=16777216,
    sample_size=-1)
""")
con.execute(f"""
CREATE VIEW m AS
SELECT * FROM read_json('{meta}', format='newline_delimited', maximum_object_size=16777216,
    sample_size=20000)
""")

q("review schema", "DESCRIBE SELECT * FROM r")
q("meta schema", "DESCRIBE SELECT * FROM m")
q("row counts", "SELECT (SELECT count(*) FROM r) AS reviews, (SELECT count(*) FROM m) AS meta_rows")

q(
    "timestamp unit",
    """
SELECT min(timestamp) AS min_ts, max(timestamp) AS max_ts,
       min(length(CAST(timestamp AS VARCHAR))) AS min_digits,
       max(length(CAST(timestamp AS VARCHAR))) AS max_digits,
       to_timestamp(min(timestamp) / 1000) AS min_if_ms,
       to_timestamp(max(timestamp) / 1000) AS max_if_ms
FROM r""",
)

q(
    "review field names (helpful_vote vs helpful_votes)",
    """
SELECT column_name FROM (DESCRIBE SELECT * FROM r) WHERE column_name ILIKE 'helpful%'""",
)

q(
    "nulls and invalid values in reviews",
    """
SELECT count(*) FILTER (WHERE parent_asin IS NULL OR parent_asin = '') AS no_parent_asin,
       count(*) FILTER (WHERE rating IS NULL) AS no_rating,
       count(*) FILTER (WHERE rating < 1 OR rating > 5) AS rating_out_of_range,
       count(*) FILTER (WHERE timestamp IS NULL) AS no_timestamp,
       count(*) FILTER (WHERE user_id IS NULL OR user_id = '') AS no_user
FROM r""",
)

q(
    "exact duplicate rows by (user_id, parent_asin, timestamp)",
    """
SELECT count(*) AS total_rows,
       count(DISTINCT (user_id, parent_asin, timestamp)) AS distinct_keys,
       count(*) - count(DISTINCT (user_id, parent_asin, timestamp)) AS duplicate_rows
FROM r""",
)

q(
    "products",
    """
SELECT count(DISTINCT parent_asin) AS products_in_reviews,
       (SELECT count(DISTINCT parent_asin) FROM m) AS products_in_meta,
       count(DISTINCT parent_asin) FILTER (WHERE parent_asin IN (SELECT parent_asin FROM m))
           AS products_with_meta
FROM r""",
)

q(
    "meta: missing price / main_category",
    """
SELECT count(*) AS meta_rows,
       count(*) FILTER (WHERE price IS NULL) AS no_price,
       count(*) FILTER (WHERE main_category IS NULL) AS no_main_category
FROM m""",
)

# Timestamps are epoch milliseconds (verified above: all values fall in 2000-2023 as ms).
# rv_raw keeps duplicates; rv drops duplicate (user_id, parent_asin, timestamp) keys.
VALID = "parent_asin IS NOT NULL AND parent_asin <> '' AND rating BETWEEN 1 AND 5"
con.execute(f"""
CREATE VIEW rv_raw AS
SELECT parent_asin, rating, to_timestamp(timestamp / 1000) AS ts FROM r WHERE {VALID}
""")
con.execute(f"""
CREATE VIEW rv AS
SELECT parent_asin, rating, ts FROM (
    SELECT parent_asin, rating, to_timestamp(timestamp / 1000) AS ts,
           row_number() OVER (PARTITION BY user_id, parent_asin, timestamp) AS rn
    FROM r WHERE {VALID}
) WHERE rn = 1
""")


def make_views(src: str, suffix: str) -> None:
    con.execute(f"""CREATE VIEW first_seen{suffix} AS
        SELECT parent_asin, min(ts) AS first_ts FROM {src} GROUP BY parent_asin""")
    con.execute(f"""CREATE VIEW early{suffix} AS
        SELECT v.parent_asin, count(*) AS early_n, avg(v.rating) AS early_rating
        FROM {src} v JOIN first_seen{suffix} f USING (parent_asin)
        WHERE v.ts < f.first_ts + INTERVAL 90 DAY
        GROUP BY v.parent_asin""")


make_views("rv", "")
make_views("rv_raw", "_raw")

q("data end date", "SELECT max(ts) AS last_review_ts FROM rv")

q(
    "KEY (raw, with duplicates): products by reviews in first 90 days",
    """
SELECT count(*) AS products_total,
       count(*) FILTER (WHERE early_n >= 1) AS ge1,
       count(*) FILTER (WHERE early_n >= 3) AS ge3,
       count(*) FILTER (WHERE early_n >= 5) AS ge5
FROM early_raw""",
)

q(
    "KEY (deduplicated): products by reviews in first 90 days",
    """
SELECT count(*) AS products_total,
       count(*) FILTER (WHERE early_n >= 1) AS ge1,
       count(*) FILTER (WHERE early_n >= 3) AS ge3,
       count(*) FILTER (WHERE early_n >= 5) AS ge5
FROM early""",
)

q(
    "KEY: of those, products with a full 12+ months of history after the first review",
    """
SELECT count(*) FILTER (WHERE e.early_n >= 1) AS ge1_with_12m,
       count(*) FILTER (WHERE e.early_n >= 3) AS ge3_with_12m,
       count(*) FILTER (WHERE e.early_n >= 5) AS ge5_with_12m
FROM early e JOIN first_seen f USING (parent_asin)
WHERE f.first_ts + INTERVAL 15 MONTH <= (SELECT max(ts) FROM rv)""",
)

q(
    "early rating distribution for products with >=3 early reviews",
    """
SELECT CASE WHEN early_rating < 3.5 THEN 'low (<3.5)'
            WHEN early_rating < 4.5 THEN 'medium (3.5-4.5)'
            ELSE 'high (>=4.5)' END AS grp,
       count(*) AS products
FROM early WHERE early_n >= 3 GROUP BY 1 ORDER BY 1""",
)

q(
    "cohort year of first review (products with >=3 early reviews)",
    """
SELECT year(f.first_ts) AS cohort, count(*) AS products
FROM early e JOIN first_seen f USING (parent_asin)
WHERE e.early_n >= 3 GROUP BY 1 ORDER BY 1""",
)

# Provisional outcome check: share of products with >=1 review in months 10-12 after the first
# review, i.e. ts in [first + 9 months, first + 12 months). Only products whose full
# 90-day window and month-12 are observed (first + 15 months <= data end). Step 2 finalizes this.
q(
    "PROVISIONAL: retention in months 10-12 by early-rating group (>=3 early reviews)",
    """
WITH base AS (
    SELECT e.parent_asin, e.early_rating,
           CASE WHEN e.early_rating < 3.5 THEN '1 low (<3.5)'
                WHEN e.early_rating < 4.5 THEN '2 medium (3.5-4.5)'
                ELSE '3 high (>=4.5)' END AS grp,
           f.first_ts
    FROM early e JOIN first_seen f USING (parent_asin)
    WHERE e.early_n >= 3 AND f.first_ts + INTERVAL 15 MONTH <= (SELECT max(ts) FROM rv)
), flag AS (
    SELECT b.parent_asin, b.grp,
           count(*) FILTER (WHERE v.ts >= b.first_ts + INTERVAL 9 MONTH
                              AND v.ts <  b.first_ts + INTERVAL 12 MONTH) > 0 AS retained
    FROM base b JOIN rv v USING (parent_asin)
    GROUP BY b.parent_asin, b.grp
)
SELECT grp, count(*) AS products, count(*) FILTER (WHERE retained) AS retained,
       round(100.0 * count(*) FILTER (WHERE retained) / count(*), 1) AS retained_pct
FROM flag GROUP BY grp UNION ALL
SELECT '0 all', count(*), count(*) FILTER (WHERE retained),
       round(100.0 * count(*) FILTER (WHERE retained) / count(*), 1) FROM flag
ORDER BY grp""",
)

q(
    "products with >=3 early reviews that still have a review after day 90 (needed for Cox)",
    """
SELECT count(*) AS ge3_products,
       count(*) FILTER (WHERE last_ts >= first_ts + INTERVAL 90 DAY) AS active_after_90d
FROM (SELECT e.parent_asin, f.first_ts, (SELECT max(ts) FROM rv x WHERE x.parent_asin = e.parent_asin) AS last_ts
      FROM early e JOIN first_seen f USING (parent_asin) WHERE e.early_n >= 3)""",
)
