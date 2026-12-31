# Databricks setup (Step 3)

Checked on 2026-12-31 through the Databricks CLI v1.33.0 with a personal access token (scope `all-apis`). Only facts observed there are listed.

## Workspace

| Item | Observed |
|---|---|
| Cloud and region | AWS, metastore `aws_eu_west_1` |
| Catalog | `workspace` (managed), plus system catalogs `system` and a samples catalog |
| Classic clusters | none listed (`clusters list` is empty) |
| SQL warehouse | one, `Serverless Starter Warehouse`: 2X-Small, serverless, Photon, auto-stop 10 minutes, 1 cluster max |
| Plan / quotas | **not verified.** The API does not report them. Check Compute and Settings in the UI. |

## Objects created for the project

| Object | Name |
|---|---|
| Schema | `workspace.amazon` |
| Volume (managed) | `workspace.amazon.landing` |

Remote layout in the Volume:

```
/Volumes/workspace/amazon/landing/category=<name>/reviews/batch=YYYY-MM/reviews.jsonl.gz
/Volumes/workspace/amazon/landing/category=<name>/reviews/batches.json
/Volumes/workspace/amazon/landing/category=<name>/meta/meta_<name>.jsonl.gz
```

## Credentials

`DATABRICKS_HOST` and `DATABRICKS_TOKEN` live in the local `.env` (ignored by git). Tokens are created with scope `all-apis` and a 30-day lifetime. "Auto-scope" stays off, because a token restricted to the scopes it used would later fail on new APIs.

## Landing flow

1. `downloader` saves the raw files locally with a manifest (size and sha256).
2. `slicer` splits reviews into monthly batches without changing any line. Appliances: 2,128,605 rows in 242 batches (2000-10 to 2023-09), sum of batch rows equals the source row count, output is byte-deterministic.
3. `uploader` copies batches and metadata into the Volume with `databricks fs cp --overwrite`, so a re-run replaces files with identical ones and cannot duplicate data.

The local machine acts as the landing agent. Whether the Databricks compute can download from the internet directly was not tested, since this flow does not need it.
