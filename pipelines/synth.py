"""Synthetic stand-in for hydrological model ensemble output plus a gauge/forecast archive.

Run `python -m pipelines.synth --corrupt` to produce a feed that must fail QC.
"""
import argparse
import csv
from datetime import date
from pathlib import Path

import numpy as np

from pipelines.reference import STATIONS

N_MEMBERS = 20
N_LEADS = 5
N_HISTORY = 400

# Truth discharge per lead day as a multiple of q2: A calm, B above q5, C above q2 only.
SCENARIO = {
    "ST-01": [0.5, 0.5, 0.55, 0.5, 0.45],
    "ST-02": [0.8, 1.2, 1.8, 2.2, 1.5],
    "ST-03": [0.7, 0.9, 1.1, 1.25, 1.1],
}


def _history(rng, st):
    obs = 0.5 * st["q2"] * rng.lognormal(0, 0.5, N_HISTORY)
    shared = rng.normal(0, 0.15, (N_HISTORY, 1))
    members = rng.normal(0, 0.30, (N_HISTORY, N_MEMBERS))
    return obs, obs[:, None] * st["bias"] * np.exp(shared + members)


def _forecast(rng, sid, st):
    truth = np.array(SCENARIO[sid]) * st["q2"]
    shared = rng.normal(0, 0.15)
    members = rng.normal(0, 0.30, (N_LEADS, N_MEMBERS))
    return truth[:, None] * st["bias"] * np.exp(shared + members)


def write_sample(data_dir, issue_date=None, seed=42, corrupt=False):
    issue_date = issue_date or date.today().isoformat()
    rng = np.random.default_rng(seed)
    out = Path(data_dir)
    out.mkdir(parents=True, exist_ok=True)
    history, rows = {}, []
    for sid, st in STATIONS.items():
        obs, ens = _history(rng, st)
        history[f"{sid}_obs"], history[f"{sid}_ens"] = obs, ens
        fc = _forecast(rng, sid, st)
        for lead in range(N_LEADS):
            for m in range(N_MEMBERS):
                rows.append({
                    "station_id": sid, "issue_date": issue_date, "lead_day": lead + 1,
                    "member": m + 1, "discharge_m3s": f"{fc[lead, m]:.2f}",
                })
    if corrupt:
        rows[3]["discharge_m3s"] = "nan"
        rows[10]["discharge_m3s"] = "-5.0"
        del rows[20]
    np.savez(out / "history.npz", **history)
    with open(out / "forecast.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data/sample")
    ap.add_argument("--corrupt", action="store_true")
    args = ap.parse_args()
    write_sample(args.data_dir, corrupt=args.corrupt)
    print(f"wrote sample data to {args.data_dir} (corrupt={args.corrupt})")
