"""Daily flow: ingest -> QC -> verify gate -> bias-correct/score -> bulletin -> atomic publish.

Runs under Prefect when installed (`pip install .[orchestration]`), plain Python otherwise.
"""
import argparse
import csv
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import numpy as np

from ml_risk import bulletin, postprocess, risk, verification
from pipelines import schema, stac, synth
from pipelines.reference import DISTRICTS, STATIONS

try:
    from prefect import flow, task  # type: ignore[reportMissingImports]
except ImportError:  # keeps the demo runnable without Prefect
    def _passthrough(*args, **kwargs):
        if len(args) == 1 and callable(args[0]) and not kwargs:
            return args[0]
        return lambda fn: fn

    flow = task = _passthrough

DDL = """
CREATE TABLE IF NOT EXISTS station_forecast_prob (
  station_id TEXT NOT NULL, issue_date TEXT NOT NULL, lead_day INTEGER NOT NULL,
  valid_date TEXT NOT NULL, median_q REAL, p_q2 REAL, p_q5 REAL, p_q20 REAL,
  p_impact REAL, alert_level TEXT, p_trigger REAL,
  PRIMARY KEY (station_id, issue_date, lead_day));
CREATE TABLE IF NOT EXISTS district_risk (
  district TEXT NOT NULL, issue_date TEXT NOT NULL, alert_level TEXT NOT NULL,
  p_trigger REAL, peak_lead_day INTEGER, peak_station TEXT, p_impact REAL,
  expected_affected INTEGER, PRIMARY KEY (district, issue_date));
"""


def _atomic_write(path, text):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)  # readers see the old file or the new one, never a partial write


def _upsert(conn, table, keys, rows):
    cols = list(rows[0])
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c not in keys)
    sql = (f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
           f"ON CONFLICT({','.join(keys)}) DO UPDATE SET {updates}")  # same SQL works on Postgres
    conn.executemany(sql, [tuple(r[c] for c in cols) for r in rows])


@task(retries=2, retry_delay_seconds=60)
def ingest(data_dir):
    d = Path(data_dir)
    if not (d / "forecast.csv").exists():
        synth.write_sample(d)
    with open(d / "forecast.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    with np.load(d / "history.npz") as z:
        history = {sid: (z[f"{sid}_obs"], z[f"{sid}_ens"]) for sid in STATIONS}
    return rows, history


@task
def validate(rows):
    return schema.validate_forecast(rows, STATIONS, synth.N_LEADS, synth.N_MEMBERS)


@task
def verify(history):
    report = verification.holdout_verification(history, STATIONS)
    verification.release_gate(report)
    return report


@task
def score(issue_date, arrays, history):
    records = []
    for sid, st in STATIONS.items():
        obs, ens = history[sid]
        mapper = postprocess.QuantileMapper.fit(ens.ravel(), obs)
        corrected = mapper.apply(arrays[sid])
        p_wet = DISTRICTS[st["district"]]["p_wet"]
        records += risk.station_lead_records(sid, st, corrected, issue_date, p_wet)
    return records, risk.score_districts(records, STATIONS, DISTRICTS)


def _geojson(districts):
    features = []
    for r in districts:
        x0, y0, x1, y1 = DISTRICTS[r["district"]]["bbox"]
        ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
        features.append({"type": "Feature", "properties": r,
                         "geometry": {"type": "Polygon", "coordinates": [ring]}})
    return {"type": "FeatureCollection", "features": features}


@task
def publish(out, issue_date, n_rows, records, districts, bull, verif, started):
    """Data first, STAC item next, run report last, so the catalog never points at missing data."""
    with closing(sqlite3.connect(out / "ews.sqlite")) as conn, conn:
        conn.executescript(DDL)
        _upsert(conn, "station_forecast_prob", ["station_id", "issue_date", "lead_day"], records)
        _upsert(conn, "district_risk", ["district", "issue_date"], districts)

    _atomic_write(out / "district_risk.geojson", json.dumps(_geojson(districts)))
    facts = bull.pop("facts")
    _atomic_write(out / "bulletin.json",
                  json.dumps({"issue_date": issue_date, "facts": facts, **bull}, indent=2))

    boxes = [d["bbox"] for d in DISTRICTS.values()]
    bbox = (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))
    alerts = {lv: sum(d["alert_level"] == lv for d in districts) for lv in risk.LEVELS}
    (out / "stac").mkdir(exist_ok=True)
    _atomic_write(out / "stac" / "collection.json",
                  json.dumps(stac.build_collection(bbox, issue_date), indent=2))
    item = stac.build_item(
        issue_date, bbox,
        {"ews:alerts": alerts, "ews:bss": verif["bss"], "ews:qc_rows": n_rows,
         "ews:synthetic": True},
        {"risk": {"href": "../district_risk.geojson", "type": "application/geo+json",
                  "roles": ["data"]},
         "timeseries": {"href": "../ews.sqlite", "type": "application/vnd.sqlite3",
                        "roles": ["data"]}},
    )
    stac.validate_item(item)
    _atomic_write(out / "stac" / "item.json", json.dumps(item, indent=2))

    report = {"status": "published", "issue_date": issue_date, "qc_rows": n_rows,
              "verification": verif, "alerts": alerts, "bulletin_source": bull["source"],
              "duration_s": round(time.time() - started, 2), "finished_at": time.time()}
    _atomic_write(out / "run_report.json", json.dumps(report, indent=2))
    (out / "last_failure.json").unlink(missing_ok=True)
    return report


@flow(name="icpac-ews-daily", log_prints=True)
def ews_flow(data_dir="data/sample", out_dir="out", llm=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    try:
        rows, history = ingest(data_dir)
        issue_date, arrays = validate(rows)
        verif = verify(history)
        records, districts = score(issue_date, arrays, history)
        facts = bulletin.build_facts(issue_date, districts)
        bull = {**bulletin.generate_bulletin(facts, llm), "facts": facts}
        n_rows = sum(a.size for a in arrays.values())
        return publish(out, issue_date, n_rows, records, districts, bull, verif, started)
    except Exception as exc:
        failure = {"error": type(exc).__name__, "detail": str(exc), "at": time.time()}
        _atomic_write(out / "last_failure.json", json.dumps(failure, indent=2))
        raise  # previous good products stay in place and keep being served


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data/sample")
    ap.add_argument("--out-dir", default="out")
    args = ap.parse_args()
    rep = ews_flow(data_dir=args.data_dir, out_dir=args.out_dir)
    print(json.dumps({k: rep[k] for k in ("issue_date", "alerts", "bulletin_source")}, indent=2))
    print(f"products in {args.out_dir}/ ; bulletin: {args.out_dir}/bulletin.json")
