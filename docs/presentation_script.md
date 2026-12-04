# Presentation Script (target 7-8 min, 9:30 hard stop)

Pre-flight: terminal in repo root with venv active, `out/` already generated once, GitHub repo tab on
the README, `docs/architecture.md` Mermaid diagram open, a second terminal ready for the corrupt-feed demo.

## 0:00-1:30  Problem and role scope

**Show:** README title and the Mermaid diagram.

> "ICPAC needs forecasts that a forecaster can trust at 06:00 every day, across models, clouds and
> countries. I built a small slice of that chain with synthetic data so you can inspect every layer.
> The key framing: hydrologists own what the river does, calibration and warning policy. I own whether the
> number that reaches the forecaster is fresh, validated, traceable and safe to release."

**Transition:** "Let me walk the data from model output to a bulletin."

## 1:30-4:00  Architecture and data-to-impact flow

**Show:** diagram, then `docs/architecture.md` boundary table.

1. "Ensemble discharge arrives from the model chain. First gate is a data contract: columns, ranges,
   completeness, one issue time. A bad feed stops the run."
2. "Valid data is written as cloud-native products and cataloged with STAC. Here it is GeoJSON and
   SQLite; in production COG/Zarr in object storage, PostGIS/Timescale, and pgstac behind eoAPI with
   TiTiler and tipg."
3. "Then ML: quantile mapping to remove bias, ensemble members to exceedance probabilities at 2, 5 and
   20-year thresholds, and a small Bayesian network combining flood state and soil wetness into impact
   probability, then people at risk."
4. "Before anything is published, a verification gate: Brier skill and RMSE against climatology."

**Transition:** "Here is the code that does this."

## 4:00-6:30  Code and repo walkthrough

**Show / run:**

| Time | Action | Say |
| --- | --- | --- |
| 4:00 | `python -m pipelines.flow` | "One command, 0.3s. Alerts: one NONE, one WATCH, one WARNING." |
| 4:30 | open `pipelines/schema.py` | "Every defect class is explicit and reported together." |
| 4:50 | open `ml_risk/postprocess.py` | "Note the extrapolation: floods exceed the training range, so clamping would cap the peak." |
| 5:15 | open `out/run_report.json` | "BSS about 0.6, RMSE roughly 44 to 16 after correction. POD/FAR on held-out data." |
| 5:40 | open `ml_risk/bulletin.py`, then `tests/test_bulletin.py` | "The LLM can word it but not add facts. Fake number, wrong level, unknown district all fall back." |
| 6:10 | `python -m pipelines.synth --corrupt && python -m pipelines.flow` | "Rejected. Last good product untouched, failure recorded." |

**Transition:** "That is correctness. Now safe delivery."

## 6:30-8:00  DevOps, reliability and guardrails

**Show:** `.github/workflows/ci.yml`, `infra/helm/ews/templates/deployment.yaml`, `infra/terraform/main.tf`.

- "CI: lint, tests, STAC schema validation, helm lint plus kubeconform, terraform validate, and a
  container smoke test as the non-root user."
- "Deployment: two replicas, `maxUnavailable: 0`, liveness and readiness probes, limits, read-only root
  filesystem, dropped capabilities. CronJob with `concurrencyPolicy: Forbid` and a deadline."
- "Argo CD syncs from Git: release is a PR, rollback is a revert."
- "Readiness only requires that a product exists. Staleness is a metric and an alert, not an outage."
- "Terraform: one variable selects GCP or AWS for the same bucket contract."

**Transition:** "Finally, how this lands at ICPAC."

## 8:00-9:30  Closing and scaling to ICPAC

> "To scale: replace the synthetic feed with the real model chain behind Prefect or ecFlow, publish
> COG/Zarr and pgstac through eoAPI, put calibration and thresholds under review as config, add rolling
> verification against observations and impact reports, and run the same chart on staging then
> production per country. First 90 days: inventory the chains and their failure modes, put
> contracts and monitoring on the most critical one, and get the release path to be a reviewed PR with
> rollback. Questions?"

**Buffer:** if running over, skip the Terraform detail (7:40) and the `postprocess.py` code stop (4:50).

## Likely tough questions

**1. How do you meet a daily deadline without breaking live portals?**
Never publish in place. Products are written atomically, the STAC item and run report last, and the API
serves last-known-good if a run fails. Rollouts use `maxUnavailable: 0` and readiness gating. Retries
and a hard job deadline bound a run; if the deadline is missed we alert on `ews_data_age_seconds` and
the forecaster sees an explicit stale flag rather than a silent gap. Backfills are idempotent upserts.

**2. How do you prevent LLM hallucinations in early warnings?**
The LLM never computes anything. Facts come from the risk module; the draft is checked so every number,
district and alert level traces to those facts, with forbidden phrases and a mandatory draft disclaimer.
Any violation or outage returns the deterministic template. A forecaster approves every bulletin, and
rejected drafts are logged for review. I would also add language checks for translations.

**3. How portable is this across clouds?**
Containers, Helm and Argo CD are cloud-neutral. Storage sits behind a module contract (versioned,
private bucket) and a variable switches GCP/AWS; data formats (COG, Zarr, STAC, SQL) are open. The
honest limits are managed services such as IAM, networking and databases, which need per-cloud modules
and a tested migration, not just a variable.

**4. How do you handle verification and governance?**
Every run computes Brier skill, RMSE, POD/FAR/CSI and stores them with the product and in STAC. A gate
blocks unskilled output. In production I add rolling verification against observations and impact
reports, reliability diagrams, and a model-change process: hydrologists sign off scientifically, CI
re-verifies on a fixed benchmark set, staging runs in shadow, then promotion by PR.

**5. Where does your role stop and the hydrologists' start?**
They own model structure, calibration, return-period thresholds and warning policy. I own reproducible
execution, contracts, observability, release safety and making their decisions config-as-code with
review. If a model changes, I do not judge its science; I make sure it is verified against the agreed
benchmark and can be rolled back.
