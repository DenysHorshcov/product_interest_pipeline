"""Step 2 local prototype: metrics + Kaplan-Meier curves for one category.

Usage:  python prototype/run_prototype.py [Appliances]
Reads data/raw/category=<name>/, caches interim files under data/interim/ (not committed),
writes the figure to docs/figures/.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analysis.metrics import clean_reviews, product_lifecycle  # noqa: E402
from src.analysis.survival import eligible_for_survival, fit_km, plot_km  # noqa: E402

category = sys.argv[1] if len(sys.argv) > 1 else "Appliances"
raw_file = Path("data/raw") / f"category={category}" / f"{category}.jsonl.gz"
interim = Path("data/interim")
interim.mkdir(parents=True, exist_ok=True)
fig_dir = Path("docs/figures")
fig_dir.mkdir(parents=True, exist_ok=True)

cache = interim / f"{category}_reviews.parquet"
if not cache.exists():
    duckdb.execute(f"""
        COPY (SELECT user_id, parent_asin, rating, timestamp
              FROM read_json('{raw_file.as_posix()}', format='newline_delimited',
                             maximum_object_size=16777216, sample_size=-1))
        TO '{cache.as_posix()}' (FORMAT PARQUET)
    """)
raw = pd.read_parquet(cache)

clean, counts = clean_reviews(raw)
print("cleaning:", counts)

mart = product_lifecycle(clean)
mart.to_parquet(interim / f"{category}_mart.parquet")
print(f"data end used: {clean['ts'].max()}   products: {len(mart)}")

for min_early in (1, 3, 5):
    sub = mart[mart["early_n"] >= min_early]
    obs = sub[sub["window_observed"]]
    print(
        f"min_early={min_early}: products={len(sub)}, with observed month-12 window={len(obs)}, "
        f"retained 10-12 = {obs['retained_10_12'].mean():.1%}, "
        f"inactive (event) = {sub['inactive'].mean():.1%}"
    )

main = mart[(mart["early_n"] >= 3) & mart["window_observed"]]
print("\nretention 10-12 by early-rating group (min_early=3, window observed):")
print(
    main.groupby("early_group", observed=True)["retained_10_12"]
    .agg(products="size", retained="sum", share="mean")
    .round(3)
    .to_string()
)

elig = eligible_for_survival(mart, 3)
print(f"\nsurvival sample (>=3 early reviews, active after day 90): {len(elig)}")
print(
    elig.groupby("early_group", observed=True)["inactive"].agg(n="size", events="sum").to_string()
)

fitted = fit_km(mart, 3)
for group, km in fitted.items():
    print(f"median survival, {group}: {km.median_survival_time_:.1f} months")
plot_km(
    fitted,
    (fig_dir / f"km_{category}.png").as_posix(),
    f"{category}: how long products keep attracting reviews (min 3 early reviews)",
)
print("figure saved")
