from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from uuid import UUID

import pytest

from app import analytics
from app.analytics import ReportQuery, calculate_report
from app.attribution import Touch, credits_for_deal
from app.security import Actor


def identifier(value):
    return UUID(int=value)


CLOSE = datetime(2026, 7, 15, tzinfo=UTC)
LEAD_ID = identifier(123)
TOUCHES = [
    Touch(
        identifier(i),
        LEAD_ID,
        identifier(i),
        source,
        CLOSE - timedelta(days=90 - 30 * i),
    )
    for i, source in enumerate(
        ("google_ads", "linkedin_ads", "offline_events"), start=1
    )
]


@pytest.mark.parametrize(
    "model,expected",
    [
        ("first_touch", [60_000_000]),
        ("last_touch", [60_000_000]),
        ("multi_touch", [20_000_000, 20_000_000, 20_000_000]),
    ],
)
def test_golden_attribution(model, expected):
    credits = credits_for_deal(TOUCHES, CLOSE, 60_000_000, model)
    assert [credit.amount_minor for credit in credits] == expected
    assert sum(credit.deal_credit for credit in credits) == Fraction(1)
    assert credits[0].touch == TOUCHES[2 if model == "last_touch" else 0]


def test_allocation_conserves_paise_handles_ties_and_excludes_duplicate_or_ineligible_events():
    touches = [
        *TOUCHES[:2],
        TOUCHES[1],
        Touch(
            identifier(8),
            LEAD_ID,
            identifier(2),
            "linkedin_ads",
            TOUCHES[1].occurred_at,
        ),
        Touch(
            identifier(6),
            LEAD_ID,
            identifier(1),
            "google_ads",
            CLOSE + timedelta(seconds=1),
        ),
        Touch(
            identifier(7),
            LEAD_ID,
            identifier(1),
            "google_ads",
            CLOSE - timedelta(days=181),
        ),
    ]
    credits = credits_for_deal(touches, CLOSE, 5, "multi_touch")
    assert [(credit.touch.id.int, credit.amount_minor) for credit in credits] == [
        (1, 2),
        (2, 2),
        (8, 1),
    ]
    assert credits_for_deal([], CLOSE, 5, "last_touch")[0].touch is None


@pytest.mark.parametrize("model", ["first_touch", "last_touch", "multi_touch"])
def test_report_counts_unique_leads_and_reconciles_credit_and_filters(
    monkeypatch, model
):
    def fixture(*_args):
        campaign_rows = [
            {
                "id": touch.campaign_id,
                "source": touch.source,
                "name": touch.source,
                "target_industry": "IT",
            }
            for touch in TOUCHES
        ]
        leads = [
            {
                "id": LEAD_ID,
                "funnel_stage": "BOFU",
                "created_at": TOUCHES[0].occurred_at,
                "industry": "IT",
            }
        ]
        deals = [
            {
                "id": identifier(4),
                "lead_id": LEAD_ID,
                "stage": "WON",
                "amount_minor": 60_000_001,
                "stage_at": CLOSE,
            },
            {
                "id": identifier(5),
                "lead_id": LEAD_ID,
                "stage": "LOST",
                "amount_minor": 40_000_000,
                "stage_at": CLOSE,
            },
            {
                "id": identifier(6),
                "lead_id": identifier(999),
                "stage": "OPEN",
                "amount_minor": 12_000_000,
                "stage_at": None,
            },
        ]
        spend = [
            {
                "campaign_id": identifier(1),
                "date": date(2026, 5, 1),
                "amount_minor": 10_000_000,
            }
        ]
        return campaign_rows, leads, {LEAD_ID: TOUCHES}, deals, spend

    monkeypatch.setattr(analytics, "load_report_rows", fixture)
    actor = Actor(
        identifier(11),
        identifier(12),
        "Demo",
        "INR",
        "UTC",
        "human",
        "cro",
        None,
        frozenset(),
    )
    query = ReportQuery(
        date_from=date(2026, 5, 1), date_to=date(2026, 8, 1), model=model
    )
    report = calculate_report(actor, query, now=datetime(2026, 8, 5, tzinfo=UTC))
    assert report["totals"]["won_revenue"] == "600000.01"
    assert report["totals"]["leads"] == 1 and report["conversion_rate"] == 1
    assert report["funnel"]["BOFU"] == 1
    assert report["unattributed"]["pipeline"] == "120000.00"
    if model == "multi_touch":
        assert report["cohorts"][0]["payback_month"] == 2
    filtered = calculate_report(
        actor,
        query.model_copy(update={"channel": "google_ads"}),
        now=datetime(2026, 8, 5, tzinfo=UTC),
    )
    google = next(row for row in report["groups"] if row["key"] == "google_ads")
    assert filtered["totals"]["won_revenue"] == google["won_revenue"]
    assert filtered["totals"]["spend"] == google["spend"]
