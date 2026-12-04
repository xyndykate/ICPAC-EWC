# Architecture and Scope Boundary

## End-to-end story

1. **Forcing and model outputs.** Meteorological forcing (NWP/satellite rainfall) drives hydrological and
   hydraulic models (GeoFSM, HYPE, MIKE Hydro, GeoFlow, RIM2D, Fast Flood, FloodPROOFS/Continuum).
   They emit ensemble discharge or inundation fields on a schedule.
2. **Ingest and contract.** Each feed is checked against an explicit contract: columns, ranges,
   completeness (stations x leads x members), duplicates, a single issue time. Any defect stops the run
   before publishing (`pipelines/schema.py`).
3. **Cloud-native storage and catalog.** Rasters become COGs, multi-dimensional forecasts become Zarr
   (VirtualiZarr to avoid copying archives), vectors and time series land in PostGIS/TimescaleDB.
   A STAC item per forecast cycle makes it discoverable through eoAPI (pgstac + TiTiler + tipg).
   The demo writes GeoJSON/SQLite and a schema-valid STAC item.
4. **ML post-processing and impact scoring.** Quantile mapping removes systematic bias; ensemble members
   become exceedance probabilities at 2/5/20-year thresholds; a small Bayesian network combines flood
   state and antecedent wetness into impact probability; exposure turns that into people at risk.
5. **Verification and release gate.** Holdout Brier skill, RMSE, POD/FAR/CSI are computed on every run.
   A product without skill over climatology, or with a correction that degrades RMSE, is not published.
6. **Guarded bulletin.** Facts are computed deterministically. An LLM may only rephrase them; a guard
   rejects any ungrounded number, district, alert level, forbidden phrase or missing disclaimer and falls
   back to a template. A duty forecaster approves every bulletin.
7. **Orchestration, GitOps, observability.** Prefect/ecFlow schedules the flow; Docker images are built
   in CI; Helm + Argo CD deploy from Git; Terraform provisions storage on GCP or AWS; Prometheus metrics
   (data age, QC rows, BSS, alert counts, last-run-failed) drive alerting.

## Boundary of responsibility

| Hydrologists / partners own | This role owns |
| --- | --- |
| Model structure, calibration, return-period thresholds | Running the models reliably on schedule, containerized and reproducible |
| Choice of bias-correction approach, scientific validity of skill | Implementing it as tested code, with verification gates and metrics |
| Impact definitions, vulnerability and exposure data | Data contracts, QC, versioned schemas, lineage in STAC |
| Warning levels and dissemination policy | Making thresholds config-as-code with review, and the bulletin guardrails |
| Scientific sign-off on a model change | Release safety: CI, staged rollout, rollback, no downtime for live portals |

One-liner: *I do not decide what the river does or what the warning policy is. I make sure the number
that reaches a forecaster is fresh, validated, traceable and never silently wrong.*

## Failure modes designed for

| Failure | Behaviour |
| --- | --- |
| Late or malformed upstream feed | QC fails, last good product served, `ews_last_run_failed=1`, `ews_data_age_seconds` grows and alerts |
| Model without skill after a change | Release gate blocks publish |
| Pipeline crash mid-publish | Atomic file replace; STAC item and run report written last |
| Re-run or backfill | Idempotent upserts |
| Bad release of the API | `maxUnavailable: 0`, readiness gating, Argo CD rollback via Git revert |
| LLM hallucination or outage | Guard rejects, deterministic template used |
