import json
import sqlite3
from contextlib import closing

import pytest

from pipelines import flow, schema, stac, synth

ISSUE = "2026-12-03"


def _run(tmp_path, corrupt=False):
    data = tmp_path / "data"
    synth.write_sample(data, issue_date=ISSUE, corrupt=corrupt)
    return flow.ews_flow(data_dir=str(data), out_dir=str(tmp_path / "out"))


def _count(out, table):
    with closing(sqlite3.connect(out / "ews.sqlite")) as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_end_to_end_products_and_alert_levels(tmp_path):
    report = _run(tmp_path)
    out = tmp_path / "out"
    assert report["status"] == "published"

    geo = json.loads((out / "district_risk.geojson").read_text())
    levels = {f["properties"]["district"]: f["properties"]["alert_level"] for f in geo["features"]}
    assert levels == {"District-A": "NONE", "District-B": "WARNING", "District-C": "WATCH"}

    stac.validate_item(json.loads((out / "stac" / "item.json").read_text()))
    bulletin = json.loads((out / "bulletin.json").read_text())
    assert bulletin["requires_human_approval"] is True
    assert _count(out, "station_forecast_prob") == 15


def test_rerun_is_idempotent(tmp_path):
    _run(tmp_path)
    _run(tmp_path)
    out = tmp_path / "out"
    assert _count(out, "station_forecast_prob") == 15
    assert _count(out, "district_risk") == 3


def test_bad_feed_fails_closed_and_keeps_last_good(tmp_path):
    _run(tmp_path)
    out = tmp_path / "out"
    before = (out / "run_report.json").read_text()

    with pytest.raises(schema.QCError):
        _run(tmp_path, corrupt=True)

    assert (out / "run_report.json").read_text() == before
    assert (out / "last_failure.json").exists()


def test_qc_reports_every_defect_class(tmp_path):
    synth.write_sample(tmp_path, issue_date=ISSUE, corrupt=True)
    import csv

    with open(tmp_path / "forecast.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    with pytest.raises(schema.QCError) as exc:
        schema.validate_forecast(rows, flow.STATIONS, synth.N_LEADS, synth.N_MEMBERS)
    text = " ".join(exc.value.errors)
    assert "range check" in text and "expected 300 valid unique records" in text
