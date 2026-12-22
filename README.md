# Product Interest Pipeline

**Question:** do early ratings (first 90 days) predict how long products keep attracting customer interest, and does this differ between categories?

Data: [Amazon Reviews 2023](https://amazon-reviews-2023.github.io) (McAuley Lab, UCSD). Reviews are treated as a signal of customer interest, not sales.

> Status: Phase A, data check (go / no-go). See `docs/data_profile.md`.

## Architecture (target)

```
downloader -> UC Volume (landing) -> Bronze (Delta) -> Silver + quarantine -> Gold (dbt)
           -> analysis (survival, correlation) -> Power BI / Streamlit
Orchestration: Airflow. CI: GitHub Actions. Infra: Terraform.
```

## Layout

| Path | Purpose |
|---|---|
| `src/pipeline/ingest` | Download, manifest, monthly batch slicing |
| `src/pipeline/spark` | Bronze / Silver jobs and data quality rules |
| `src/analysis` | Metrics and statistics |
| `prototype` | Local DuckDB prototype |
| `dbt` | Gold models and tests |
| `airflow` | DAGs and Docker Compose |
| `databricks` | Asset Bundle and job definitions |
| `dashboard` | Power BI and Streamlit |
| `infra` | Terraform |
| `docs` | Data profile, decision records, runbook |

`data/` holds raw files locally and is never committed.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e ".[dev,analysis]"
python -m src.pipeline.ingest.downloader --category Appliances
pytest
```
