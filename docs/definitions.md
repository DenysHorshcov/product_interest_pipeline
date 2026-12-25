# Definitions (final for Step 2)

Implemented in `src/analysis/metrics.py` and covered by `tests/test_metrics.py`. All times are UTC. Input `timestamp` is epoch milliseconds (verified in `data_profile.md`).

| Term | Definition |
|---|---|
| Product | `parent_asin` |
| Valid review | non-empty `parent_asin`, `rating` from 1 to 5, `timestamp` present and between 1996-05-01 and 2023-09-30 |
| Duplicate | same `(user_id, parent_asin, timestamp)`. The first row is kept. |
| First review | earliest valid review of the product in the data (not its launch date) |
| Early window | reviews with fewer than 90 days since the first review (day 89 inside, day 90 outside) |
| Early rating / early count | mean rating and number of reviews in the early window. The metadata `average_rating` is not used. |
| Main threshold | at least **3** early reviews. Sensitivity checks use 1 and 5. |
| Cohort | calendar year of the first review |
| Early-rating group | low (< 3.5), medium (3.5 to < 4.5), high (>= 4.5). Cut points are a working choice and can be revisited. |
| Lifetime | last review minus first review, in days |
| Inactive (event) | last review + 12 months <= data end (last valid review in the data) |
| Censored | not inactive, so still active when the data ends. Its duration runs to the data end. |
| Active after window | lifetime >= 90 days. Only these products enter the survival analysis. |
| Retained in months 10-12 | at least one review in `[first + 9 months, first + 12 months)` |
| Window observed | first review + 12 months <= data end. Retention is undefined (not false) when this is false. |

## Changes from earlier notes

- "Inactive" is judged from the last review, so a product that goes quiet for 12 months and later returns counts as active until its final review. This is the usual simplification for lifetime data.
- Retention is only evaluated when month 12 is observed (first review + 12 months <= data end). The Step 1 profile used a stricter 15 months, so its retention counts were smaller (15,972 products instead of 16,777 for the main threshold).
- A timestamp outside 1996-05-01 to 2023-09-30 is rejected as a data error. This catches seconds read as milliseconds.

## Known limitations of these definitions

- The first review in the data is not the launch date, so old products that appear late are treated as new.
- Products whose first review is close to the data end have little observed time. They enter the survival analysis as censored.
- The number of early reviews is strongly related to retention (see `prototype_results.md`), so any link between rating and retention must be checked with it as a control.
