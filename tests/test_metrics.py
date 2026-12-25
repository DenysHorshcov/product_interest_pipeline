"""Unit tests for src/analysis/metrics.py on the hand-written sample (tests/sample_data.py).

Expected values were derived by hand from the dates in the sample.
"""

from __future__ import annotations

import pandas as pd
import pytest

from src.analysis.metrics import clean_reviews, product_lifecycle
from tests.sample_data import DATA_END, sample_reviews


@pytest.fixture(scope="module")
def cleaned():
    return clean_reviews(sample_reviews())


@pytest.fixture(scope="module")
def mart(cleaned):
    clean, _ = cleaned
    return product_lifecycle(clean, data_end=DATA_END).set_index("parent_asin")


def test_reject_reasons_and_row_balance(cleaned):
    clean, counts = cleaned
    assert counts["missing_parent_asin"] == 2  # "" and None
    assert counts["rating_out_of_range"] == 2  # 0 and 6
    assert counts["timestamp_out_of_range"] == 1  # seconds read as milliseconds -> 1970
    assert counts["missing_timestamp"] == 1
    assert counts["duplicates_removed"] == 1
    rejected = sum(
        counts[k]
        for k in (
            "missing_parent_asin",
            "rating_out_of_range",
            "timestamp_out_of_range",
            "missing_timestamp",
        )
    )
    assert counts["rows_in"] == 31
    # every input row is either clean, rejected or a removed duplicate
    assert counts["rows_in"] == counts["rows_clean"] + rejected + counts["duplicates_removed"]
    assert len(clean) == counts["rows_clean"] == 24


def test_products_with_only_broken_rows_are_absent(mart):
    assert set(mart.index) == {"A", "B", "C", "D", "F", "G"}


def test_early_window_boundary_is_strict(mart):
    # A: day 89 is inside, day 90 is outside -> 3 early reviews (5, 4, 3)
    assert mart.loc["A", "early_n"] == 3
    assert mart.loc["A", "early_rating"] == pytest.approx(4.0)


def test_duplicate_does_not_count_twice(mart):
    assert mart.loc["A", "total_reviews"] == 6


def test_early_rating_and_group(mart):
    assert mart.loc["B", "early_rating"] == pytest.approx(7 / 3)
    assert mart.loc["B", "early_group"] == "low"
    assert mart.loc["A", "early_group"] == "medium"
    assert mart.loc["C", "early_group"] == "high"


def test_below_threshold_product(mart):
    assert mart.loc["C", "early_n"] == 2


def test_cohort_is_first_review_year(mart):
    assert mart.loc["A", "cohort"] == 2020
    assert mart.loc["B", "cohort"] == 2022
    assert mart.loc["F", "cohort"] == 2019


def test_lifetime_and_inactive(mart):
    assert mart.loc["A", "lifetime_days"] == pytest.approx(397)  # 2020-01-01 -> 2021-02-01
    assert bool(mart.loc["A", "inactive"]) is True
    assert mart.loc["A", "duration_days"] == pytest.approx(397)
    assert mart.loc["B", "lifetime_days"] == pytest.approx(31)


def test_censored_product_duration_runs_to_data_end(mart):
    assert bool(mart.loc["C", "inactive"]) is False
    assert mart.loc["C", "duration_days"] == pytest.approx(121)  # 2023-03-01 -> 2023-06-30
    assert bool(mart.loc["D", "inactive"]) is False
    assert mart.loc["D", "duration_days"] == pytest.approx(272)  # 2022-10-01 -> 2023-06-30


def test_active_after_early_window(mart):
    assert bool(mart.loc["A", "active_after_window"]) is True
    assert bool(mart.loc["B", "active_after_window"]) is False  # last review on day 31
    assert bool(mart.loc["C", "active_after_window"]) is True  # last review on day 92


def test_retention_window_is_lower_inclusive_upper_exclusive(mart):
    assert mart.loc["A", "retained_10_12"] == True  # noqa: E712  review on 2020-11-15
    assert mart.loc["F", "retained_10_12"] == True  # noqa: E712  exactly first + 9 months
    assert mart.loc["G", "retained_10_12"] == False  # noqa: E712  exactly first + 12 months
    assert mart.loc["B", "retained_10_12"] == False  # noqa: E712  nothing in the window


def test_retention_is_undefined_when_window_not_observed(mart):
    assert not mart.loc["C", "window_observed"]
    assert not mart.loc["D", "window_observed"]
    assert pd.isna(mart.loc["C", "retained_10_12"])
    assert pd.isna(mart.loc["D", "retained_10_12"])
