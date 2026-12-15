"""Acquisition-cohort forecasts with a concave spend response."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from statistics import mean
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field

from app.analytics import money
from app.db import engine
from app.import_formats import SOURCES
from app.security import Actor
from app.tables import (
    campaign_spend,
    campaigns,
    deals,
    lead_score_history,
    leads,
    model_versions,
    touchpoints,
)

Budget = Annotated[
    Decimal, Field(ge=0, le=100_000_000, max_digits=11, decimal_places=2)
]


class WhatIf(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: str = Field(max_length=40)
    additional_budget: Budget
    currency: str = Field(min_length=3, max_length=3)
    as_of: date | None = None
    scenario: Literal["base", "conservative", "optimistic"] = "base"


class Allocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    budget: Budget
    currency: str = Field(min_length=3, max_length=3)
    minimums: dict[str, Budget] = Field(default_factory=dict, max_length=5)
    caps: dict[str, Budget] = Field(default_factory=dict, max_length=5)
    as_of: date | None = None


@dataclass(frozen=True)
class Baseline:
    spend: float
    leads: float
    qualification: float
    conversion: float
    deal_value: float
    time_to_win: tuple[int, ...]
    sample_size: int
    scored: int
    won: int
    observed_qualified_revenue: float = 0


def basis_date(as_of: date | None, actor: Actor) -> date:
    today = datetime.now(ZoneInfo(actor.timezone)).date()
    if as_of is not None and as_of > today:
        raise ValueError("Forecast observation date cannot be in the future")
    return as_of or today


def lead_gain(baseline: Baseline, additional: float, alpha: float) -> float:
    return baseline.leads * ((1 + additional / baseline.spend) ** alpha - 1)


def baseline_from_observations(
    actor: Actor,
    as_of: date,
    cohort_start: date | None = None,
    cohort_end: date | None = None,
) -> tuple[dict[str, Baseline], dict]:
    cutoff = cohort_end or as_of - timedelta(days=90)
    start = cohort_start or cutoff - timedelta(days=180)
    if cutoff > as_of - timedelta(days=90) or start > cutoff:
        raise ValueError("Planning cohorts must have at least 90 days of observation")
    scope = actor.workspace_id
    first = (
        sa.select(
            touchpoints.c.lead_id,
            touchpoints.c.source,
            sa.func.row_number()
            .over(
                partition_by=touchpoints.c.lead_id,
                order_by=(touchpoints.c.occurred_at, touchpoints.c.id),
            )
            .label("position"),
        )
        .where(
            touchpoints.c.workspace_id == scope,
            sa.cast(touchpoints.c.occurred_at, sa.Date) <= cutoff,
        )
        .subquery()
    )
    acquired = (
        sa.select(
            leads.c.id,
            leads.c.created_at,
            first.c.source,
        )
        .join(first, sa.and_(first.c.lead_id == leads.c.id, first.c.position == 1))
        .where(
            leads.c.workspace_id == scope,
            sa.cast(
                sa.func.timezone(actor.timezone, leads.c.created_at), sa.Date
            ).between(start, cutoff),
        )
    )
    acquired_ids = acquired.with_only_columns(leads.c.id)
    with (
        engine()
        .connect()
        .execution_options(isolation_level="REPEATABLE READ") as connection
    ):
        planner_model = None
        if cohort_start is None and cohort_end is None:
            planner_model = (
                connection.execute(
                    sa.select(
                        model_versions.c.id,
                        model_versions.c.config,
                    ).where(
                        model_versions.c.workspace_id == scope,
                        model_versions.c.model_type == "planner",
                        model_versions.c.status == "ACTIVE",
                    )
                )
                .mappings()
                .one_or_none()
            )
        acquisitions = connection.execute(acquired).mappings().all()
        spend = dict(
            connection.execute(
                sa.select(
                    campaigns.c.source,
                    sa.func.sum(campaign_spend.c.amount_minor),
                )
                .join(
                    campaign_spend,
                    sa.and_(
                        campaign_spend.c.workspace_id == campaigns.c.workspace_id,
                        campaign_spend.c.campaign_id == campaigns.c.id,
                    ),
                )
                .where(
                    campaigns.c.workspace_id == scope,
                    campaign_spend.c.currency == actor.currency,
                    campaign_spend.c.date.between(start, cutoff),
                )
                .group_by(campaigns.c.source)
            ).all()
        )
        won = (
            connection.execute(
                sa.select(
                    deals.c.lead_id,
                    deals.c.amount_minor,
                    deals.c.closed_at,
                )
                .where(
                    deals.c.workspace_id == scope,
                    deals.c.stage == "WON",
                    deals.c.currency == actor.currency,
                    sa.cast(
                        sa.func.timezone(actor.timezone, deals.c.closed_at), sa.Date
                    )
                    <= as_of,
                    deals.c.lead_id.in_(acquired_ids),
                )
                .order_by(deals.c.closed_at, deals.c.id)
            )
            .mappings()
            .all()
        )
        snapshots = (
            connection.execute(
                sa.select(
                    lead_score_history.c.lead_id,
                    lead_score_history.c.good,
                    lead_score_history.c.scored_at,
                )
                .where(
                    lead_score_history.c.workspace_id == scope,
                    lead_score_history.c.lead_id.in_(acquired_ids),
                )
                .order_by(lead_score_history.c.scored_at, lead_score_history.c.id)
            )
            .mappings()
            .all()
        )

    first_win, first_score = {}, {}
    for row in won:
        first_win.setdefault(row["lead_id"], row)
    for row in snapshots:
        first_score.setdefault(row["lead_id"], row)
    observations = defaultdict(list)
    for row in acquisitions:
        observations[row["source"]].append(row)

    valid = {}
    counts = {}
    for source, rows in observations.items():
        acquired_count = len(rows)
        scored = 0
        good = 0
        won_amounts = []
        win_days = []
        for row in rows:
            score = first_score.get(row["id"])
            outcome = first_win.get(row["id"])
            if (
                not score
                or score["scored_at"] > row["created_at"] + timedelta(days=14)
                or (outcome and score["scored_at"] >= outcome["closed_at"])
            ):
                continue
            scored += 1
            if score["good"]:
                good += 1
                if outcome:
                    won_amounts.append(outcome["amount_minor"] / 100)
                    win_days.append(
                        max(0, (outcome["closed_at"] - row["created_at"]).days)
                    )
        counts[source] = {
            "acquired": acquired_count,
            "scored": scored,
            "qualified": good,
            "won_qualified": len(won_amounts),
        }
        if (
            spend.get(source, 0) > 0
            and scored >= 5
            and scored * 2 >= acquired_count
            and good
            and won_amounts
        ):
            monthly_scale = 30 / ((cutoff - start).days + 1)
            valid[source] = Baseline(
                float(spend[source]) * monthly_scale / 100,
                acquired_count * monthly_scale,
                good / scored,
                len(won_amounts) / good,
                mean(won_amounts),
                tuple(sorted(win_days)),
                acquired_count,
                scored,
                len(won_amounts),
                sum(won_amounts) * monthly_scale,
            )
    if (
        planner_model
        and planner_model["config"].get("algorithm") == "learned"
        and date.fromisoformat(planner_model["config"]["activated_on"]) <= as_of
    ):
        configuration = planner_model["config"]
        valid.update(
            {
                channel: Baseline(**inputs)
                for channel, inputs in configuration["channels"].items()
            }
        )
        return valid, {
            "cohort_from": date.fromisoformat(configuration["training_from"]),
            "cohort_to": date.fromisoformat(configuration["training_to"]),
            "as_of": as_of,
            "support": counts,
            "planner_model_version": str(planner_model["id"]),
        }
    return valid, {
        "cohort_from": start,
        "cohort_to": cutoff,
        "as_of": as_of,
        "support": counts,
    }


def forecast(actor: Actor, request: WhatIf) -> dict:
    if request.currency != actor.currency or request.channel not in SOURCES:
        raise ValueError("Use a configured channel and the workspace currency")
    baselines, evidence = baseline_from_observations(
        actor, basis_date(request.as_of, actor)
    )
    baseline = baselines.get(request.channel)
    common = dict(
        currency=actor.currency,
        channel=request.channel,
        additional_budget=str(request.additional_budget),
        **evidence,
    )
    if baseline is None:
        return dict(status="insufficient_data", **common)
    alpha, conversion_factor = {
        "base": (0.65, 1.0),
        "conservative": (0.5, 0.8),
        "optimistic": (0.85, 1.0),
    }[request.scenario]
    additional = float(request.additional_budget)
    acquired = lead_gain(baseline, additional, alpha)
    qualified = acquired * baseline.qualification
    conversion = baseline.conversion * conversion_factor
    expected_deals = qualified * conversion
    revenue = expected_deals * baseline.deal_value
    observation = baseline.time_to_win
    recovery = (
        next(
            (
                month
                for month in range(observation[-1] // 30 + 1)
                if revenue
                * sum(day // 30 <= month for day in observation)
                / len(observation)
                >= additional
            ),
            None,
        )
        if additional > 0
        else None
    )
    response_curve = [
        {
            "budget": f"{point:.2f}",
            "additional_leads": lead_gain(baseline, point, alpha),
        }
        for point in sorted(
            {
                min(100_000_000, additional * portion)
                for portion in (0, 0.25, 0.5, 0.75, 1, 1.25, 1.5)
            }
        )
    ]
    return dict(
        status="estimated",
        **common,
        assumptions={
            "alpha": alpha,
            "conversion_factor": conversion_factor,
            "booked_revenue": True,
        },
        baseline={
            "spend": f"{baseline.spend:.2f}",
            "leads": baseline.leads,
            "qualification": baseline.qualification,
            "conversion": conversion,
            "average_won_value": f"{baseline.deal_value:.2f}",
        },
        additional_leads=acquired,
        good_leads=qualified,
        expected_deals=expected_deals,
        expected_revenue=f"{revenue:.2f}",
        response_curve=response_curve,
        recovery_month=recovery,
        recovery_status="not_applicable"
        if additional == 0
        else "reached"
        if recovery is not None
        else "not_reached",
        scenario_range={
            "conservative": f"{lead_gain(baseline, additional, 0.5) * baseline.qualification * baseline.conversion * 0.8 * baseline.deal_value:.2f}",
            "optimistic": f"{lead_gain(baseline, additional, 0.85) * baseline.qualification * baseline.conversion * baseline.deal_value:.2f}",
        },
    )


def incremental_revenue(baseline: Baseline, quarter_minor: int) -> float:
    return (
        3
        * lead_gain(baseline, quarter_minor / 300, 0.65)
        * baseline.qualification
        * baseline.conversion
        * baseline.deal_value
    )


def allocate_budget(
    baselines: dict[str, Baseline],
    budget_minor: int,
    lower: dict[str, int],
    upper: dict[str, int],
) -> dict[str, int]:
    allocation = {source: lower.get(source, 0) for source in sorted(baselines)}
    caps = {source: upper.get(source, budget_minor) for source in allocation}
    if (
        not set(lower) <= set(allocation)
        or not set(upper) <= set(allocation)
        or any(allocation[source] > caps[source] for source in allocation)
        or not sum(allocation.values()) <= budget_minor <= sum(caps.values())
    ):
        raise ValueError(
            "Budget and channel constraints are infeasible for the available cohorts"
        )
    remaining = budget_minor - sum(allocation.values())
    step = max(1, budget_minor // 1000)
    while remaining:
        increments = {
            source: min(caps[source] - current, step, remaining)
            for source, current in allocation.items()
            if current < caps[source]
        }
        best = max(
            increments,
            key=lambda source: (
                (
                    incremental_revenue(
                        baselines[source], allocation[source] + increments[source]
                    )
                    - incremental_revenue(baselines[source], allocation[source])
                )
                / increments[source]
            ),
        )
        allocation[best] += increments[best]
        remaining -= increments[best]
    return allocation


def recommend(actor: Actor, request: Allocation) -> dict:
    if request.currency != actor.currency:
        raise ValueError("Use the workspace currency")
    baselines, evidence = baseline_from_observations(
        actor, basis_date(request.as_of, actor)
    )
    if not baselines:
        return dict(status="insufficient_data", currency=actor.currency, **evidence)
    budget = int(request.budget * 100)
    distribution = allocate_budget(
        baselines,
        budget,
        {key: int(amount * 100) for key, amount in request.minimums.items()},
        {key: int(amount * 100) for key, amount in request.caps.items()},
    )
    proposed = []
    for source, allocation in distribution.items():
        baseline = baselines[source]
        monthly = allocation / 300
        expected_leads = 3 * lead_gain(baseline, monthly, 0.65)
        proposed.append(
            {
                "channel": source,
                "baseline_quarter_spend": f"{baseline.spend * 3:.2f}",
                "allocation": money(allocation),
                "expected_additional_leads": expected_leads,
                "expected_won_revenue": f"{incremental_revenue(baseline, allocation):.2f}",
            }
        )
    return dict(
        status="estimated",
        currency=actor.currency,
        budget=money(budget),
        channels=proposed,
        excluded_channels=sorted(set(SOURCES) - set(baselines)),
        expected_won_revenue=f"{sum(incremental_revenue(baselines[source], allocation) for source, allocation in distribution.items()):.2f}",
        assumption="The incremental quarterly budget is split into three equal monthly investments per channel.",
        **evidence,
    )
