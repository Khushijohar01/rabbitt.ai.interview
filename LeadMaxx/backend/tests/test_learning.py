from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from app.learning import skill_markdown, validate_planner
from app.learning_evaluation import Observation, evaluate_outcomes
from app.planning import Baseline


def fixture():
    start = datetime(2026, 3, 1, tzinfo=UTC)
    return [
        Observation(
            UUID(int=index + 1),
            {
                "fit": float(index % 2),
                "role": 0.5,
                "engagement": 0.7,
                "source": 0.8,
                "intent": float(index % 2),
            },
            index % 2,
            start + timedelta(days=index - 15),
            start + timedelta(days=index),
        )
        for index in range(100)
    ]


def test_temporal_validation_rejects_post_outcome_and_repeated_leads():
    rows = fixture()
    late = replace(rows[-1], lead_id=UUID(int=900), scored_at=rows[-1].closed_at)
    replay = replace(rows[0], closed_at=rows[-1].closed_at)
    candidate, evidence = evaluate_outcomes([*rows, late, replay])
    assert candidate["algorithm"] == "logistic"
    assert evidence["samples"] == 100 and evidence["training"] == 70
    assert evidence["validation"] == 30 and evidence["eligible"]
    assert evidence["candidate_brier"] < evidence["constant_probability_brier"]


def test_underperforming_and_sparse_models_cannot_pass():
    rows = [
        replace(
            row,
            features={
                "fit": 1.0,
                "role": 1.0,
                "engagement": 1.0,
                "source": 1.0,
                "intent": 1.0,
            },
        )
        for row in fixture()
    ]
    _, result = evaluate_outcomes(rows)
    assert not result["eligible"]
    candidate, result = evaluate_outcomes(rows[:20])
    assert candidate is None and not result["eligible"]


def test_planner_holdout_support_and_skill_uses_aggregate_evidence():
    train = Baseline(50_000, 100, 0.5, 0.5, 4000, (10, 20), 100, 100, 25, 100_000)
    holdout = replace(train, spend=100_000, observed_qualified_revenue=150_000)
    candidates, metrics = validate_planner(
        {"google_ads": train, "sparse": train}, {"google_ads": holdout}
    )
    assert list(candidates) == ["google_ads"]
    assert (
        metrics["google_ads"]["holdout_absolute_error"]
        < metrics["google_ads"]["persistence_absolute_error"]
    )
    markdown = skill_markdown(
        date(2026, 10, 1),
        {"samples": 100, "eligible": False},
        {"eligible": True, "channels": metrics},
        {"scoring": None, "planner": UUID(int=1)},
    )
    assert "100 distinct pre-outcome" in markdown and "google_ads" in markdown
    assert "@" not in markdown and "Synthetic" in markdown
