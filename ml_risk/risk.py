"""Threshold alerts plus a tiny Bayesian network: flood state x antecedent wetness -> impact."""
from datetime import date, timedelta

import numpy as np

from ml_risk.postprocess import exceedance_prob

LEVELS = ("NONE", "WATCH", "WARNING", "EMERGENCY")
# (level, threshold key, minimum ensemble probability); first match wins
RULES = (("EMERGENCY", "q20", 0.30), ("WARNING", "q5", 0.40), ("WATCH", "q2", 0.50))
# P(impact | flood_state, soil) as (dry, wet); expert-elicited in production, illustrative here
IMPACT_CPT = {
    "low": (0.01, 0.02),
    "moderate": (0.10, 0.25),
    "high": (0.40, 0.65),
    "extreme": (0.75, 0.90),
}


def alert_level(p):
    """p: {"q2": .., "q5": .., "q20": ..} exceedance probabilities -> (level, triggering prob)."""
    for level, key, min_p in RULES:
        if p[key] >= min_p:
            return level, p[key]
    return "NONE", p["q2"]


def impact_probability(members, station, p_wet):
    members = np.asarray(members)
    states = np.select(
        [members >= station["q20"], members >= station["q5"], members >= station["q2"]],
        ["extreme", "high", "moderate"],
        default="low",
    )
    return float(sum(
        np.mean(states == s) * ((1 - p_wet) * dry + p_wet * wet)
        for s, (dry, wet) in IMPACT_CPT.items()
    ))


def station_lead_records(sid, station, corrected, issue_date, p_wet):
    """corrected: array[lead, member] of bias-corrected discharge."""
    records = []
    for i, members in enumerate(corrected):
        p = {k: float(exceedance_prob(members, station[k])) for k in ("q2", "q5", "q20")}
        level, p_trigger = alert_level(p)
        records.append({
            "station_id": sid,
            "issue_date": issue_date,
            "lead_day": i + 1,
            "valid_date": (date.fromisoformat(issue_date) + timedelta(days=i + 1)).isoformat(),
            "median_q": round(float(np.median(members)), 1),
            "p_q2": round(p["q2"], 3),
            "p_q5": round(p["q5"], 3),
            "p_q20": round(p["q20"], 3),
            "p_impact": round(impact_probability(members, station, p_wet), 3),
            "alert_level": level,
            "p_trigger": round(p_trigger, 3),
        })
    return records


def score_districts(records, stations, districts):
    """Worst alert across the district's gauges and leads; people at risk rounded to 100s."""
    scored = []
    for name, d in districts.items():
        recs = [r for r in records if stations[r["station_id"]]["district"] == name]
        best = max(recs, key=lambda r: (LEVELS.index(r["alert_level"]), r["p_impact"]))
        affected = d["population"] * d["vulnerability"] * best["p_impact"]
        scored.append({
            "district": name,
            "issue_date": best["issue_date"],
            "alert_level": best["alert_level"],
            "p_trigger": best["p_trigger"],
            "peak_lead_day": best["lead_day"],
            "peak_station": best["station_id"],
            "p_impact": best["p_impact"],
            "expected_affected": int(round(affected, -2)),
        })
    return scored
