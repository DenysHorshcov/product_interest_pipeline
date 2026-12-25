"""Product-level metrics: early rating, cohort, lifetime, inactivity, retention.

Definitions (final for Step 2, see docs/definitions.md):
- Product: parent_asin.
- First review: earliest review of the product in the data (not the launch date).
- Early window: reviews with days_since_first < 90 (strict, so day 90 is outside).
- Early rating: mean rating of early-window reviews. Early count: their number.
- Cohort: calendar year (UTC) of the first review.
- Inactive: last review + 12 months <= data end. Otherwise censored at data end.
- Lifetime: last review - first review, in days.
- Retained in months 10-12: at least one review in [first + 9 months, first + 12 months).
  Only defined when first + 12 months <= data end (window_observed).

All times are UTC. Input timestamps are epoch milliseconds.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DATASET_START = pd.Timestamp("1996-05-01")  # coverage stated by the dataset
DEFAULT_DATASET_END = pd.Timestamp("2023-09-30")

REJECT_MISSING_PARENT = "missing_parent_asin"
REJECT_MISSING_TS = "missing_timestamp"
REJECT_RATING = "rating_out_of_range"
REJECT_TS_RANGE = "timestamp_out_of_range"


def clean_reviews(
    raw: pd.DataFrame,
    dataset_start: pd.Timestamp = DATASET_START,
    dataset_end: pd.Timestamp = DEFAULT_DATASET_END,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Validate, convert timestamps and drop duplicates.

    Needs columns user_id, parent_asin, rating, timestamp (epoch ms).
    Returns (clean reviews with a naive-UTC `ts` column, counts per reject reason + duplicates).
    A row gets the first reason that applies, in the order of the REJECT_* constants.
    """
    df = raw[["user_id", "parent_asin", "rating", "timestamp"]].copy()
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")

    parent_bad = df["parent_asin"].isna() | (df["parent_asin"].astype("string").str.strip() == "")
    ts_missing = df["timestamp"].isna()
    rating_bad = df["rating"].isna() | (df["rating"] < 1) | (df["rating"] > 5)

    ts = pd.to_datetime(df["timestamp"], unit="ms", errors="coerce")
    ts_range_bad = ts.isna() | (ts < dataset_start) | (ts > dataset_end)

    reason = pd.Series(pd.NA, index=df.index, dtype="string")
    # assign in reverse priority so the highest-priority reason wins
    reason[ts_range_bad & ~ts_missing] = REJECT_TS_RANGE
    reason[rating_bad] = REJECT_RATING
    reason[ts_missing] = REJECT_MISSING_TS
    reason[parent_bad] = REJECT_MISSING_PARENT

    counts = {k: int(v) for k, v in reason.value_counts().items()}
    ok = reason.isna()
    clean = df[ok].assign(ts=ts[ok])
    before = len(clean)
    clean = clean.drop_duplicates(subset=["user_id", "parent_asin", "timestamp"], keep="first")
    counts["duplicates_removed"] = before - len(clean)
    counts["rows_in"] = len(raw)
    counts["rows_clean"] = len(clean)
    return clean.reset_index(drop=True), counts


def product_lifecycle(
    reviews: pd.DataFrame,
    data_end: pd.Timestamp | None = None,
    early_days: int = 90,
    inactive_months: int = 12,
    retention_window: tuple[int, int] = (9, 12),
    group_edges: tuple[float, float] = (3.5, 4.5),
) -> pd.DataFrame:
    """One row per product. `reviews` must be the output of clean_reviews."""
    r = reviews[["parent_asin", "rating", "ts"]].copy()
    if data_end is None:
        data_end = r["ts"].max()

    g = r.groupby("parent_asin")["ts"]
    prod = pd.DataFrame({"first_ts": g.min(), "last_ts": g.max(), "total_reviews": g.size()})

    r = r.join(prod["first_ts"], on="parent_asin")
    days_since_first = (r["ts"] - r["first_ts"]).dt.total_seconds() / 86400
    early = (
        r[days_since_first < early_days]
        .groupby("parent_asin")["rating"]
        .agg(early_n="size", early_rating="mean")
    )

    lo = r["first_ts"] + pd.DateOffset(months=retention_window[0])
    hi = r["first_ts"] + pd.DateOffset(months=retention_window[1])
    in_window = (r["ts"] >= lo) & (r["ts"] < hi)
    retained = in_window.groupby(r["parent_asin"]).any().rename("retained_window")

    out = prod.join(early).join(retained)
    out["early_n"] = out["early_n"].fillna(0).astype(int)

    out["cohort"] = out["first_ts"].dt.year
    out["lifetime_days"] = (out["last_ts"] - out["first_ts"]).dt.total_seconds() / 86400
    out["inactive"] = out["last_ts"] + pd.DateOffset(months=inactive_months) <= data_end
    out["duration_days"] = np.where(
        out["inactive"],
        out["lifetime_days"],
        (data_end - out["first_ts"]).dt.total_seconds() / 86400,
    )
    out["active_after_window"] = out["lifetime_days"] >= early_days
    out["window_observed"] = out["first_ts"] + pd.DateOffset(months=retention_window[1]) <= data_end
    out["retained_10_12"] = out["retained_window"].where(out["window_observed"]).astype("boolean")
    out = out.drop(columns="retained_window")

    low, high = group_edges
    out["early_group"] = pd.cut(
        out["early_rating"],
        bins=[-np.inf, low, high, np.inf],
        right=False,
        labels=["low", "medium", "high"],
    )
    return out.reset_index()
