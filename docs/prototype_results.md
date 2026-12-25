# Prototype results: Appliances (Step 2)

Produced by `prototype/run_prototype.py` on 2026-12-25. Descriptive only: no confidence intervals, no controls, no multiple-comparison correction yet (that is Step 10).

## Cleaning

| | Rows |
|---|---|
| Reviews read | 2,128,605 |
| Rejected as invalid | 0 |
| Duplicates removed | 22,657 |
| Clean reviews | 2,105,948 |
| Products | 94,319 |

These match the Step 1 profile (distinct keys 2,105,948, products 94,319).

## Effect of the early-review threshold

| Min early reviews | Products | With month-12 window observed | Retained in months 10-12 | Inactive |
|---|---|---|---|---|
| 1 | 94,319 | 84,267 | 28.1% | 67.6% |
| 3 | 18,616 | 16,777 | 64.3% | 43.3% |
| 5 | 9,400 | 8,474 | 75.7% | 35.4% |

Retention rises steeply with the number of early reviews, regardless of rating. This is the confounding the research plan warns about (question 3): a product with many early reviews is probably more popular overall. The rating effect has to be separated from it.

## Retention in months 10-12 by early-rating group (min 3 early reviews)

| Group | Products | Retained | Share |
|---|---|---|---|
| low | 2,706 | 1,268 | 46.9% |
| medium | 5,585 | 3,736 | 66.9% |
| high | 8,486 | 5,779 | 68.1% |

The gap between low and the other two groups is large. The gap between medium and high is small. Not controlled for early review count or cohort.

## Kaplan-Meier (min 3 early reviews, still active after day 90)

Sample: 16,520 products (low 2,448, medium 5,567, high 8,505).

| Group | Events (became inactive) | Median lifetime |
|---|---|---|
| low | 1,195 | 41.0 months |
| medium | 2,291 | 62.0 months |
| high | 3,379 | 68.8 months |

Figure: `figures/km_Appliances.png`. Curves separate in the first two years. The high and medium curves are close together, and all curves have wide intervals after about 150 months where few products remain. Medians for groups with many censored products depend on how recent their cohorts are.

## What this does and does not show

- In this category, products with low early ratings stop attracting reviews sooner. This is an association in review data, not evidence that ratings cause longer interest.
- It is one category. The category comparison comes after Step 9.
