"""Static reference data. All values are synthetic placeholders, not real gauges or districts."""

# q2/q5/q20: return-period discharge thresholds (m3/s); bias: synthetic model over-forecast.
STATIONS = {
    "ST-01": {"district": "District-A", "q2": 120.0, "q5": 210.0, "q20": 340.0, "bias": 1.30},
    "ST-02": {"district": "District-B", "q2": 150.0, "q5": 260.0, "q20": 420.0, "bias": 1.25},
    "ST-03": {"district": "District-C", "q2": 180.0, "q5": 300.0, "q20": 480.0, "bias": 1.35},
}

# bbox = (min_lon, min_lat, max_lon, max_lat); p_wet = prior probability of saturated soils
DISTRICTS = {
    "District-A": {"population": 85_000, "vulnerability": 0.35, "p_wet": 0.4,
                   "bbox": (39.0, -1.0, 39.5, -0.5)},
    "District-B": {"population": 120_000, "vulnerability": 0.45, "p_wet": 0.5,
                   "bbox": (39.5, -1.0, 40.0, -0.5)},
    "District-C": {"population": 60_000, "vulnerability": 0.40, "p_wet": 0.5,
                   "bbox": (40.0, -1.0, 40.5, -0.5)},
}
