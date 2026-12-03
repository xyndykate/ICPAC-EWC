"""Data contract and QC for the incoming ensemble forecast. Fails closed on any defect."""
import math

import numpy as np

COLUMNS = ("station_id", "issue_date", "lead_day", "member", "discharge_m3s")
MAX_DISCHARGE = 50_000.0


class QCError(ValueError):
    def __init__(self, errors):
        shown = "; ".join(errors[:5]) + (f" (+{len(errors) - 5} more)" if len(errors) > 5 else "")
        super().__init__(f"QC failed: {shown}")
        self.errors = errors


def validate_forecast(raw_rows, stations, n_leads, n_members):
    """Return (issue_date, {station: array[lead, member]}) or raise QCError."""
    if not raw_rows:
        raise QCError(["feed is empty"])
    missing = set(COLUMNS) - set(raw_rows[0])
    if missing:
        raise QCError([f"missing columns: {sorted(missing)}"])

    errors, seen = [], set()
    arrays = {sid: np.full((n_leads, n_members), np.nan) for sid in stations}
    for i, r in enumerate(raw_rows, start=2):
        try:
            sid, lead = r["station_id"], int(r["lead_day"])
            member, q = int(r["member"]), float(r["discharge_m3s"])
        except (TypeError, ValueError) as exc:
            errors.append(f"row {i}: unparseable ({exc})")
            continue
        if sid not in stations:
            errors.append(f"row {i}: unknown station {sid}")
        elif not (1 <= lead <= n_leads and 1 <= member <= n_members):
            errors.append(f"row {i}: lead/member out of range")
        elif not math.isfinite(q) or not 0 <= q <= MAX_DISCHARGE:
            errors.append(f"row {i}: discharge {q} fails range check")
        elif (sid, lead, member) in seen:
            errors.append(f"row {i}: duplicate record")
        else:
            seen.add((sid, lead, member))
            arrays[sid][lead - 1, member - 1] = q

    expected = len(stations) * n_leads * n_members
    if len(seen) != expected:
        errors.append(f"expected {expected} valid unique records, got {len(seen)}")
    issue_dates = {r["issue_date"] for r in raw_rows}
    if len(issue_dates) != 1:
        errors.append(f"expected one issue_date, got {sorted(issue_dates)}")
    if errors:
        raise QCError(errors)
    return issue_dates.pop(), arrays
