# Data profile: Appliances (Step 1, go / no-go)

Measured on 2026-12-22 with `prototype/profile_appliances.py` (DuckDB reading the `.jsonl.gz` files directly, all dates in UTC). Every number below comes from that script's output. Nothing is estimated.

## Source files

| File | Size (bytes) | sha256 |
|---|---|---|
| `Appliances.jsonl.gz` (reviews) | 270,209,794 | `150f209b…9730c2` |
| `meta_Appliances.jsonl.gz` (metadata) | 66,406,659 | `5a94cffb…adf9365` |

Both sizes match the `content-length` the server reported. Full checksums are in `data/raw/category=Appliances/manifest.json` (not committed).

## Open items from `context.md`, now answered

| Question | Result |
|---|---|
| License / terms | **Not stated** on amazon-reviews-2023.github.io or on the Hugging Face card (only "Copyright © 2024, McAuley Lab"). Still unresolved. Raw data stays out of the repository. |
| Timestamp unit | **Milliseconds since epoch.** Range 972311843000 to 1694536157016, which is 2000-10-23 to 2023-09-12 only if read as ms. The 12-digit minimum is a pre-September-2001 date in ms, not seconds. |
| Helpful votes field | `helpful_vote` (singular) in the data. The GitHub Pages example (`helpful_votes`, `sort_timestamp`) does not match the files. |
| Download links | `mcauleylab.ucsd.edu/public_datasets/...` responds (HTTP 200). `datarepo.eng.ucsd.edu/...` (linked from the Hugging Face card) returned no response to a HEAD request. The first host is primary. |
| Extra columns | Both files contain a `category` column. `bought_together` in metadata is typed NULL. |

## Row counts and quality

| Measure | Value |
|---|---|
| Reviews | 2,128,605 |
| Metadata rows | 94,327 |
| Products (`parent_asin`) in reviews | 94,319 |
| Products in reviews that have metadata | 94,319 (100%) |
| Metadata rows with no reviews | 8 |
| Missing `parent_asin`, rating, timestamp or user_id | 0 each |
| Rating outside 1 to 5 | 0 |
| Duplicate rows by key `(user_id, parent_asin, timestamp)` | 22,657 (1.06% of reviews) |
| Metadata without `price` | 47,601 of 94,327 (50.5%) |
| Metadata without `main_category` | 4,676 of 94,327 (5.0%) |
| Last review in the data | 2023-09-12 16:29:17 UTC |

The dedup key is a proposal. Step 5 should confirm it by inspecting what the duplicate groups look like (identical text or not).

## Key measure: products with enough early reviews

"Early" means within 90 days of the product's first review in the data. Counts after dropping duplicate keys:

| Threshold | Products | Share of 94,319 |
|---|---|---|
| ≥ 1 early review | 94,319 | 100% (by definition) |
| ≥ 3 early reviews | 18,616 | 19.7% |
| ≥ 5 early reviews | 9,400 | 10.0% |

Without deduplication the ≥3 count is 18,985 and ≥5 is 9,557, so duplicates would overstate the ≥3 group by 369 products (2.0%).

Of these, products whose first review is at least 15 months before the data ends (so the 90-day window and months 10 to 12 are both observed):

| Threshold | Products |
|---|---|
| ≥ 1 | 80,885 |
| ≥ 3 | 15,972 |
| ≥ 5 | 8,066 |

Of the 18,616 products with ≥3 early reviews, 16,520 still have a review after day 90 (the group a Cox model would use).

### Early-rating groups (≥3 early reviews, deduplicated)

The cut points 3.5 and 4.5 are my placeholder, not a definition from `context.md`.

| Group | Products |
|---|---|
| low (< 3.5) | 3,104 |
| medium (3.5 to 4.5) | 6,155 |
| high (≥ 4.5) | 9,357 |

### Cohorts (≥3 early reviews)

Cohort years 2019 to 2022 hold 11,882 of 18,616 products (64%). 2023 has 897 (incomplete year). Before 2013 the yearly counts are under 200 each, so old cohorts are too thin to analyse separately.

## Provisional outcome check

Share of products with at least one review in months 10 to 12 after the first review (window `[first + 9 months, first + 12 months)`), among the 15,972 products with ≥3 early reviews and a fully observed window:

| Early-rating group | Products | Retained | Share |
|---|---|---|---|
| low | 2,497 | 1,220 | 48.9% |
| medium | 5,321 | 3,615 | 67.9% |
| high | 8,154 | 5,650 | 69.3% |
| all | 15,972 | 10,485 | 65.6% |

This is an uncontrolled first look, not a result. It only shows that the outcome is neither near 0% nor near 100%, so there is something to explain. The groups also differ in how many early reviews they have, which the plan lists as a confounder (research question 3). Step 2 fixes the exact definition.

## Findings that affect later steps

- **Price is unusable as a general feature**: half of the products have none, and `context.md` already notes it is the price at crawl time.
- **Time zone matters**: window arithmetic gave a different last-review time in local time (+03:00) than in UTC. All pipeline date logic must use UTC.
- **Old cohorts are thin**: the cohort-over-time question (RQ4) is meaningful for roughly 2016 to 2022 in this category.
- **Duplicates are not negligible** (1.06% of rows, 2% of the ≥3 group), so deduplication has to happen before computing early metrics.

## Decision

**Proposed: GO with the threshold of 3 early reviews on Appliances.** Reason: 18,616 products (15,972 with a fully observed window) are enough for group comparisons and for the 1/3/5 sensitivity check, and the provisional outcome varies between groups.

Awaiting confirmation before Step 2. Not decided yet:
- whether to accept 3 as the main threshold (5 leaves 9,400 products and still looks workable);
- the license question, which does not block local work but blocks publishing raw data.
