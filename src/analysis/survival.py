"""Kaplan-Meier curves of interest lifetime by early-rating group."""

from __future__ import annotations

import pandas as pd
from lifelines import KaplanMeierFitter


def eligible_for_survival(mart: pd.DataFrame, min_early: int = 3) -> pd.DataFrame:
    """Products with enough early reviews that are still active after the early window."""
    return mart[(mart["early_n"] >= min_early) & mart["active_after_window"]]


def fit_km(mart: pd.DataFrame, min_early: int = 3) -> dict[str, KaplanMeierFitter]:
    """One fitted curve per early-rating group. Event = product became inactive."""
    data = eligible_for_survival(mart, min_early)
    fitted: dict[str, KaplanMeierFitter] = {}
    for group, part in data.groupby("early_group", observed=True):
        km = KaplanMeierFitter(label=f"{group} (n={len(part)})")
        km.fit(part["duration_days"] / 30.4375, event_observed=part["inactive"])
        fitted[str(group)] = km
    return fitted


def plot_km(fitted: dict[str, KaplanMeierFitter], path: str, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5))
    for group in ("low", "medium", "high"):
        if group in fitted:
            fitted[group].plot_survival_function(ax=ax, ci_show=True)
    ax.set_xlabel("Months since first review")
    ax.set_ylabel("Share of products still attracting reviews")
    ax.set_title(title)
    ax.set_ylim(0, 1)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
