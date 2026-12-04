# icpac-ews-demo

A small, runnable slice of an operational flood and impact-based early warning chain:
ensemble forecast in, QC'd and cataloged products out, probabilistic impact risk, a guarded
advisory bulletin, and the GitOps/CI scaffolding to ship it safely. All data is synthetic.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

pytest -q                          # 20 tests: QC, ML, verification, guardrails, end-to-end
python -m pipelines.flow           # generates sample data, runs the daily flow, writes ./out
python -m pipelines.serve          # /healthz /readyz /metrics /v1/risk /v1/bulletin

# Fail-closed demo: a corrupt feed is rejected and the last good product keeps being served
python -m pipelines.synth --corrupt && python -m pipelines.flow
```

Optional: `pip install -e ".[orchestration]"` runs the same flow under Prefect (retries, UI).
STAC output check: `stac-validator validate out/stac/item.json`.

## Architecture

```mermaid
flowchart LR
  A[Forcing + hydrological model ensemble<br/>GeoFSM / HYPE / MIKE / GloFAS] --> B[Ingest + QC contract<br/>pipelines/schema.py]
  B -->|fail closed| X[(last good product keeps serving)]
  B --> C[Release gate<br/>BSS, RMSE vs climatology]
  C --> D[Bias correction + ensemble probs<br/>ml_risk/postprocess.py]
  D --> E[Thresholds + Bayesian impact<br/>ml_risk/risk.py]
  E --> F[Guarded bulletin<br/>ml_risk/bulletin.py]
  E --> G[(SQLite/Postgres upsert<br/>GeoJSON/COG/Zarr)]
  G --> H[STAC item/collection<br/>pipelines/stac.py]
  H --> I[eoAPI / TiTiler / tipg / portal]
  subgraph Platform
    J[Prefect or ecFlow] --- K[Docker + Helm + Argo CD] --- L[Terraform GCP/AWS] --- M[Prometheus metrics]
  end
```

## Layout

| Path | Purpose |
| --- | --- |
| `pipelines/` | synthetic feed, QC contract, Prefect-compatible flow, STAC builders, read-only API |
| `ml_risk/` | quantile-mapping bias correction, alert rules, Bayesian impact, verification, bulletin guard |
| `infra/helm`, `infra/argocd` | Deployment (probes, limits, non-root), CronJob, Argo CD Application |
| `infra/terraform` | portable bucket module for GCP or AWS selected by one variable |
| `.github/workflows/ci.yml` | ruff, pytest, STAC schema, helm lint + kubeconform, terraform validate, image smoke test |
| `docs/` | architecture and boundary notes, 9-minute presentation script |

## Safety properties worth inspecting

- **Fail closed**: QC or the verification gate raises; nothing is published; `last_failure.json` is written.
- **Atomic, ordered publish**: data files, then STAC item, then run report. Writes are tmp + `os.replace`.
- **Idempotent**: SQL upserts keyed on (station, issue date, lead); re-runs do not duplicate.
- **Stale is a metric, not an outage**: readiness needs a product to exist; `ews_data_age_seconds` drives alerts.
- **LLM cannot add facts**: every number, district and alert level in a draft must trace to computed facts, else the template is used.

## What is simulated vs. production

| Here | Production |
| --- | --- |
| Synthetic gauges, districts, thresholds | Calibrated model output and return periods supplied by hydrologists/partners (GeoFSM, HYPE, MIKE Hydro, GloFAS) |
| CSV + NPZ feed | NWP/model delivery via object storage, with checksums and arrival SLAs |
| GeoJSON + SQLite files | COG/Zarr (VirtualiZarr) on object storage, PostGIS/TimescaleDB hypertables, pgstac via eoAPI, TiTiler/tipg |
| Quantile mapping on a synthetic archive | Calibration on multi-year reforecasts, per-lead and per-basin, with seasonal stratification |
| Hand-set Bayesian CPT | CPT elicited from impact records and expert review; Bayesian network library |
| Holdout verification on synthetic gauges | Rolling verification against observed discharge and impact reports, reliability diagrams, governance sign-off |
| LLM is an injectable stub (`llm=None`) | Hosted/self-hosted LLM behind the same guard; forecaster approval remains mandatory |
| Single-process flow, PVC for sharing outputs | Prefect/ecFlow with work pools, object storage and DB as the shared state |
| Terraform: one bucket module, no state backend | Remote state, cluster/DB/Argo bootstrap modules, per-environment workspaces |
| Helm/Terraform not run locally | Validated in CI; Docker image built in CI |
