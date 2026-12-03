"""Bulletin drafting with grounding checks. An LLM may phrase the text; it may not add facts.

Flow: facts (computed by the risk module) -> optional LLM draft -> guard -> deterministic fallback.
"""
import re

from ml_risk.risk import LEVELS

DISCLAIMER = "DRAFT - requires duty forecaster approval before dissemination."
RETURN_PERIODS = {"2", "5", "20"}
FORBIDDEN = ("evacuate", "will flood", "guaranteed", "certain", "definitely")
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
_LEVEL = re.compile(r"\b(" + "|".join(LEVELS) + r")\b")
_DISTRICT = re.compile(r"District-[A-Z]\w*")
_RP = {"WATCH": 2, "WARNING": 5, "EMERGENCY": 20}


def build_facts(issue_date, districts):
    return {
        "issue_date": issue_date,
        "districts": [{
            "district": d["district"],
            "alert_level": d["alert_level"],
            "probability_pct": round(d["p_trigger"] * 100),
            "peak_lead_day": d["peak_lead_day"],
            "people_at_risk": d["expected_affected"],
        } for d in districts],
    }


def render_deterministic(facts):
    lines = [f"Flood Early Warning Bulletin - issued {facts['issue_date']}", DISCLAIMER]
    for d in facts["districts"]:
        if d["alert_level"] == "NONE":
            lines.append(f"- {d['district']}: NONE. No significant flood signal in the forecast.")
        else:
            lines.append(
                f"- {d['district']}: {d['alert_level']}. Peak around day {d['peak_lead_day']}; "
                f"{d['probability_pct']}% probability of exceeding the "
                f"{_RP[d['alert_level']]}-year flow. "
                f"About {d['people_at_risk']:,} people potentially affected."
            )
    return "\n".join(lines)


def check_grounding(text, facts):
    """Return a list of violations; empty means every claim traces back to the facts."""
    violations = []
    expected = {d["district"]: d["alert_level"] for d in facts["districts"]}
    allowed = set(RETURN_PERIODS)
    for d in facts["districts"]:
        allowed |= {str(d["probability_pct"]), str(d["peak_lead_day"]), str(d["people_at_risk"])}

    if "DRAFT" not in text:
        violations.append("missing DRAFT disclaimer")
    low = text.lower()
    violations += [f"forbidden phrase: {w}" for w in FORBIDDEN if w in low]

    body = text.replace(facts["issue_date"], "")
    for tok in _NUM.findall(body):
        if tok.replace(",", "") not in allowed:
            violations.append(f"ungrounded number: {tok}")
    for name in set(_DISTRICT.findall(text)) - set(expected):
        violations.append(f"unknown district: {name}")

    for line in text.splitlines():
        names = [n for n in expected if n in line]
        levels = _LEVEL.findall(line)
        if len(names) > 1 and levels:
            violations.append(f"ambiguous line mixes districts: {line[:40]}")
        elif len(names) == 1 and any(lv != expected[names[0]] for lv in levels):
            violations.append(f"wrong alert level for {names[0]}")

    for name, level in expected.items():
        if level != "NONE" and not any(name in ln and level in ln for ln in text.splitlines()):
            violations.append(f"missing {level} for {name}")
    return violations


def generate_bulletin(facts, llm=None):
    """llm: optional callable(facts) -> str. Any failure or violation falls back to the template."""
    fallback = render_deterministic(facts)
    result = {"text": fallback, "source": "deterministic", "violations": [],
              "requires_human_approval": True}
    if llm is None:
        return result
    try:
        draft = llm(facts)
    except Exception as exc:  # noqa: BLE001 - any LLM failure must degrade safely
        result["violations"] = [f"llm error: {type(exc).__name__}"]
        return result
    violations = check_grounding(draft, facts)
    if violations:
        result["violations"] = violations
    else:
        result.update(text=draft, source="llm")
    return result
