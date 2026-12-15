from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

from app import planning
from app.planning import Baseline, WhatIf, allocate_budget, forecast, lead_gain
from app.scoring import BASELINE, evaluate, factor_values
from app.security import Actor

REFERENCE = Baseline(100_000, 100, 0.4, 0.25, 50_000, (12, 40, 55, 75), 200, 200, 20)


def test_scoring_rubric_reasons_and_missing_data():
    score, factors = evaluate(
        {"fit": 1, "role": 0.75, "engagement": 0.8, "source": 0.8, "intent": 0.75},
        BASELINE,
    )
    assert score == 83
    assert factors == {
        "fit": 25,
        "role": 15,
        "engagement": 20,
        "source": 8,
        "intent": 15,
    }
    values, missing = factor_values(None, None, [])
    assert evaluate(values, BASELINE)[0] == 0 and len(missing) == 3


def test_diminishing_returns_worked_example():
    assert lead_gain(REFERENCE, 300_000, 0.5) == 100
    assert lead_gain(REFERENCE, 0, 0.5) == 0
    first = lead_gain(REFERENCE, 50_000, 0.5)
    second = lead_gain(REFERENCE, 100_000, 0.5) - first
    assert 0 < second < first


def test_what_if_matches_fixture_and_marks_missing_support(monkeypatch):
    monkeypatch.setattr(
        planning,
        "baseline_from_observations",
        lambda *_: ({"linkedin_ads": REFERENCE}, {}),
    )
    actor = Actor(
        UUID(int=1),
        UUID(int=2),
        "Sample",
        "INR",
        "UTC",
        "human",
        "cro",
        None,
        frozenset(),
    )
    request = WhatIf(
        channel="linkedin_ads",
        additional_budget=Decimal("300000"),
        currency="INR",
        as_of=date(2026, 1, 1),
    )
    result = forecast(actor, request)
    assert result["expected_deals"] == pytest.approx(
        result["additional_leads"] * 0.4 * 0.25
    )
    assert result["scenario_range"]["conservative"] == "400000.00"
    assert (
        forecast(actor, request.model_copy(update={"channel": "google_ads"}))["status"]
        == "insufficient_data"
    )


def test_quarter_allocation_conserves_budget_and_respects_bounds():
    baselines = {"google_ads": REFERENCE, "linkedin_ads": REFERENCE}
    split = allocate_budget(
        baselines, 100_001, {"google_ads": 40_000}, {"linkedin_ads": 40_000}
    )
    assert sum(split.values()) == 100_001
    assert split["google_ads"] >= 40_000 and split["linkedin_ads"] <= 40_000
    assert split == allocate_budget(
        baselines, 100_001, {"google_ads": 40_000}, {"linkedin_ads": 40_000}
    )
    with pytest.raises(ValueError, match="infeasible"):
        allocate_budget(
            baselines, 100_001, {}, {"google_ads": 40_000, "linkedin_ads": 40_000}
        )
