import pytest

from ml_risk import bulletin

FACTS = {
    "issue_date": "2026-12-03",
    "districts": [
        {"district": "District-A", "alert_level": "NONE", "probability_pct": 2,
         "peak_lead_day": 1, "people_at_risk": 0},
        {"district": "District-B", "alert_level": "WARNING", "probability_pct": 87,
         "peak_lead_day": 4, "people_at_risk": 21400},
    ],
}


def test_deterministic_text_passes_its_own_guard():
    text = bulletin.render_deterministic(FACTS)
    assert bulletin.check_grounding(text, FACTS) == []


def test_grounded_llm_draft_is_accepted():
    def llm(_):
        return ("DRAFT bulletin 2026-12-03\n"
                "- District-A: NONE. Quiet conditions.\n"
                "- District-B: WARNING. Peak on day 4, 87% chance of exceeding the 5-year flow; "
                "about 21,400 people may be affected.")

    result = bulletin.generate_bulletin(FACTS, llm)
    assert result["source"] == "llm" and result["violations"] == []


@pytest.mark.parametrize("draft, expected", [
    ("DRAFT\n- District-B: WARNING. 95% chance, 21,400 people.", "ungrounded number: 95"),
    ("DRAFT\n- District-B: EMERGENCY. 87% chance, 21,400 people.", "wrong alert level"),
    ("DRAFT\n- District-A: NONE.\n- District-Z: WARNING. 87%.", "unknown district"),
    ("DRAFT\n- District-A: NONE.", "missing WARNING for District-B"),
    ("DRAFT\n- District-B: WARNING. 87% day 4. Residents must evacuate.", "forbidden phrase"),
    ("- District-B: WARNING. 87% day 4, 21,400 people.", "missing DRAFT"),
])
def test_hallucinations_fall_back_to_template(draft, expected):
    result = bulletin.generate_bulletin(FACTS, lambda _: draft)
    assert result["source"] == "deterministic"
    assert any(expected in v for v in result["violations"])
    assert bulletin.check_grounding(result["text"], FACTS) == []


def test_llm_outage_falls_back():
    def broken(_):
        raise TimeoutError

    result = bulletin.generate_bulletin(FACTS, broken)
    assert result["source"] == "deterministic"
    assert result["violations"] == ["llm error: TimeoutError"]
