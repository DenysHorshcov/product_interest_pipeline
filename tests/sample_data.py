"""Small hand-written review sample, including broken rows.

Dates are written as ISO strings and converted to epoch milliseconds (UTC), the unit
used by the real data. Expected results are derived by hand in tests/test_metrics.py.
"""

from __future__ import annotations

import pandas as pd

DATA_END = pd.Timestamp("2023-06-30")


def ms(date: str) -> int:
    return int(pd.Timestamp(date, tz="UTC").timestamp() * 1000)


def _rows() -> list[dict]:
    rows: list[dict] = []

    def add(asin, user, rating, date_or_ts):
        ts = ms(date_or_ts) if isinstance(date_or_ts, str) else date_or_ts
        rows.append({"user_id": user, "parent_asin": asin, "rating": rating, "timestamp": ts})

    # Product A: 3 early reviews (5,4,3; the 3rd is on day 89), one on day 90 (outside),
    # one inside months 10-12, last review 2021-02-01 -> inactive. A duplicate of the first row.
    add("A", "a1", 5, "2020-01-01")
    add("A", "a1", 5, "2020-01-01")  # exact duplicate
    add("A", "a2", 4, "2020-02-01")
    add("A", "a3", 3, "2020-03-30")  # day 89, inside the early window
    add("A", "a4", 1, "2020-03-31")  # day 90, outside
    add("A", "a5", 4, "2020-11-15")  # month 10-12 window [2020-10-01, 2021-01-01)
    add("A", "a6", 4, "2021-02-01")  # last review

    # Product B: 3 early reviews (2,2,3), nothing afterwards -> inactive, not active after window
    add("B", "b1", 2, "2022-01-10")
    add("B", "b2", 2, "2022-01-20")
    add("B", "b3", 3, "2022-02-10")

    # Product C: 2 early reviews only (below threshold), still active at data end (censored)
    add("C", "c1", 5, "2023-03-01")
    add("C", "c2", 5, "2023-03-15")
    add("C", "c3", 4, "2023-06-01")

    # Product D: 3 early reviews, last review 2023-06-01; month-12 window not yet observed
    add("D", "d1", 4, "2022-10-01")
    add("D", "d2", 4, "2022-10-05")
    add("D", "d3", 4, "2022-10-10")
    add("D", "d4", 3, "2023-06-01")

    # Product F: review exactly at first + 9 months is inside the window (lower bound inclusive)
    add("F", "f1", 5, "2019-01-01")
    add("F", "f2", 5, "2019-01-02")
    add("F", "f3", 5, "2019-01-03")
    add("F", "f4", 5, "2019-10-01")

    # Product G: review exactly at first + 12 months is outside the window (upper bound exclusive)
    add("G", "g1", 1, "2019-01-01")
    add("G", "g2", 1, "2019-01-02")
    add("G", "g3", 1, "2019-01-03")
    add("G", "g4", 2, "2020-01-01")

    # Broken rows
    add("", "x1", 4, "2021-01-01")  # empty parent_asin
    add(None, "x2", 4, "2021-01-01")  # missing parent_asin
    add("E", "x3", 0, "2021-01-01")  # rating 0
    add("E", "x4", 6, "2021-01-01")  # rating 6
    add("E", "x5", 4, 1588687728)  # timestamp in seconds, i.e. a 1970 date in ms
    add("E", "x6", 4, None)  # missing timestamp
    return rows


def sample_reviews() -> pd.DataFrame:
    df = pd.DataFrame(_rows())
    df["timestamp"] = df["timestamp"].astype("Int64")
    return df
