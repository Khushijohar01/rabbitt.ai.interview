"""Shared reporting queries for REST, prompt dashboards and agent tools."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from fractions import Fraction
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field

from app.attribution import LOOKBACK_DAYS, Model, Touch, credits_for_deal, group_touches
from app.db import engine
from app.import_formats import SOURCES
from app.security import Actor
from app.tables import (
    campaign_spend,
    campaigns,
    companies,
    deal_stage_events,
    deals,
    lead_score_history,
    leads,
    touchpoints,
)

Breakdown = Literal["channel", "campaign", "industry"]


class ReportQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date_from: date | None = None
    date_to: date | None = None
    as_of: datetime | None = None
    model: Model = "first_touch"
    breakdown: Breakdown = "channel"
    channel: str | None = Field(default=None, max_length=40)
    campaign_id: UUID | None = None
    industry: str | None = Field(default=None, max_length=120)


@dataclass
class Totals:
    spend: int = 0
    pipeline: int = 0
    won_revenue: int = 0
    good_leads: int = 0
    lead_count: int = 0
    won_credit: Fraction = field(default_factory=Fraction)

    def as_dict(self, scored: bool = False) -> dict:
        return {
            "spend": money(self.spend),
            "pipeline": money(self.pipeline),
            "won_revenue": money(self.won_revenue),
            "leads": self.lead_count,
            "good_leads": self.good_leads if scored else None,
            "won_deal_credit": float(self.won_credit),
            "cost_per_lead": money(Decimal(self.spend) / self.lead_count)
            if self.lead_count
            else None,
            "cost_per_good_lead": money(Decimal(self.spend) / self.good_leads)
            if self.good_leads
            else None,
            "revenue_multiple": float(Decimal(self.won_revenue) / self.spend)
            if self.spend
            else None,
        }


def money(minor: int | Decimal) -> str:
    return f"{Decimal(minor) / 100:.2f}"


def report_window(query: ReportQuery, timezone: str, now: datetime | None = None):
    clock = now or datetime.now(UTC)
    zone = ZoneInfo(timezone)
    today = clock.astimezone(zone).date()
    end = query.date_to or today + timedelta(days=1)
    start = query.date_from or end - timedelta(days=180)
    cutoff = query.as_of or clock
    if cutoff.tzinfo is None:
        raise ValueError("Use an offset in as_of timestamps")
    if (
        start >= end
        or (end - start).days > 366
        or cutoff > clock
        or end > today + timedelta(days=1)
    ):
        raise ValueError(
            "Use a non-empty report window of up to 366 days ending by today"
        )
    lower = datetime.combine(start, time.min, zone)
    upper = min(
        datetime.combine(end, time.min, zone) - timedelta(microseconds=1), cutoff
    )
    if upper < lower:
        raise ValueError("The observation cutoff precedes the report interval")
    if query.channel and query.channel not in SOURCES:
        raise ValueError("Unknown marketing channel")
    return start, end, lower, upper


def load_report_rows(actor: Actor, start: date, upper: datetime):
    scope = actor.workspace_id
    with (
        engine()
        .connect()
        .execution_options(isolation_level="REPEATABLE READ") as connection
    ):
        channel_rows = (
            connection.execute(
                sa.select(campaigns).where(campaigns.c.workspace_id == scope)
            )
            .mappings()
            .all()
        )
        score_query = (
            sa.select(lead_score_history.c.good)
            .where(
                lead_score_history.c.workspace_id == scope,
                lead_score_history.c.lead_id == leads.c.id,
                lead_score_history.c.scored_at <= upper,
            )
            .order_by(lead_score_history.c.scored_at.desc(), lead_score_history.c.id)
            .limit(1)
            .scalar_subquery()
        )
        lead_rows = (
            connection.execute(
                sa.select(
                    leads.c.id,
                    leads.c.created_at,
                    leads.c.funnel_stage,
                    companies.c.industry,
                    score_query.label("good"),
                )
                .select_from(
                    leads.outerjoin(
                        companies,
                        sa.and_(
                            companies.c.id == leads.c.company_id,
                            companies.c.workspace_id == leads.c.workspace_id,
                        ),
                    )
                )
                .where(leads.c.workspace_id == scope, leads.c.created_at <= upper)
            )
            .mappings()
            .all()
        )
        touches = connection.execute(
            sa.select(
                touchpoints.c.id,
                touchpoints.c.lead_id,
                touchpoints.c.campaign_id,
                touchpoints.c.source,
                touchpoints.c.occurred_at,
            ).where(
                touchpoints.c.workspace_id == scope, touchpoints.c.occurred_at <= upper
            )
        ).mappings()
        touch_groups = group_touches([Touch(**row) for row in touches])
        latest = (
            sa.select(
                deal_stage_events.c.deal_id,
                deal_stage_events.c.stage,
                deal_stage_events.c.occurred_at,
                sa.func.row_number()
                .over(
                    partition_by=deal_stage_events.c.deal_id,
                    order_by=(
                        deal_stage_events.c.occurred_at.desc(),
                        deal_stage_events.c.id.desc(),
                    ),
                )
                .label("position"),
            )
            .where(
                deal_stage_events.c.workspace_id == scope,
                deal_stage_events.c.occurred_at <= upper,
            )
            .subquery()
        )
        deal_rows = (
            connection.execute(
                sa.select(
                    deals.c.id,
                    deals.c.lead_id,
                    deals.c.amount_minor,
                    sa.func.coalesce(latest.c.stage, "OPEN").label("stage"),
                    latest.c.occurred_at.label("stage_at"),
                )
                .select_from(
                    deals.outerjoin(
                        latest,
                        sa.and_(latest.c.deal_id == deals.c.id, latest.c.position == 1),
                    )
                )
                .where(
                    deals.c.workspace_id == scope,
                    deals.c.created_at <= upper,
                    deals.c.currency == actor.currency,
                )
            )
            .mappings()
            .all()
        )
        spend_rows = (
            connection.execute(
                sa.select(campaign_spend).where(
                    campaign_spend.c.workspace_id == scope,
                    campaign_spend.c.date >= start,
                    campaign_spend.c.date
                    <= upper.astimezone(ZoneInfo(actor.timezone)).date(),
                    campaign_spend.c.currency == actor.currency,
                )
            )
            .mappings()
            .all()
        )
    return channel_rows, lead_rows, touch_groups, deal_rows, spend_rows


def month_diff(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def calculate_report(
    actor: Actor, query: ReportQuery, now: datetime | None = None
) -> dict:
    start, end, lower, upper = report_window(query, actor.timezone, now)
    zone = ZoneInfo(actor.timezone)
    campaign_rows, lead_rows, touch_groups, deal_rows, spend_rows = load_report_rows(
        actor, start, upper
    )
    by_campaign = {row["id"]: row for row in campaign_rows}
    leads_by_id = {row["id"]: row for row in lead_rows}
    totals = Totals()
    groups: dict[str, Totals] = defaultdict(Totals)
    labels = {"unattributed": "Unattributed", "unknown": "Unknown or unallocated"}
    timeline: dict[date, Totals] = defaultdict(Totals)
    cohort_spend: dict[tuple[date, UUID], int] = defaultdict(int)
    cohort_wins: dict[tuple[date, UUID], dict[int, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    funnel = dict(TOFU=0, MOFU=0, BOFU=0)
    channel_exposure: dict[str, Totals] = defaultdict(Totals)
    scored = any(lead.get("good") is not None for lead in lead_rows)
    eligible_leads = set()
    won_leads = set()

    def selected(source, campaign_id, industry):
        return (
            (query.channel is None or query.channel == source)
            and (query.campaign_id is None or query.campaign_id == campaign_id)
            and (query.industry is None or query.industry == industry)
        )

    def bucket(source, campaign_id, industry):
        if query.breakdown == "industry":
            return industry or "unknown"
        if query.breakdown == "channel":
            return source or "unattributed"
        return str(campaign_id) if campaign_id else "unattributed"

    def add(field_name, value, source, campaign, industry, day=None):
        key = bucket(source, campaign, industry)
        for target in (totals, groups[key], channel_exposure[source or "unattributed"]):
            setattr(target, field_name, getattr(target, field_name) + value)
        if day is not None:
            point = timeline[day.replace(day=1)]
            setattr(point, field_name, getattr(point, field_name) + value)

    for row in campaign_rows:
        labels[str(row["id"])] = row["name"]
    labels.update(SOURCES)

    for row in spend_rows:
        campaign = by_campaign[row["campaign_id"]]
        source, industry = campaign["source"], campaign["target_industry"]
        if selected(source, campaign["id"], industry):
            add(
                "spend",
                row["amount_minor"],
                source,
                campaign["id"],
                industry,
                row["date"],
            )
            cohort_spend[(row["date"].replace(day=1), campaign["id"])] += row[
                "amount_minor"
            ]

    for lead in lead_rows:
        if not lower <= lead["created_at"] <= upper:
            continue
        ordered = sorted(
            touch_groups.get(lead["id"], []),
            key=lambda touch: (touch.occurred_at, touch.id),
        )
        first = ordered[0] if ordered else None
        source, campaign_id = (
            (first.source, first.campaign_id) if first else (None, None)
        )
        if selected(source, campaign_id, lead["industry"]):
            eligible_leads.add(lead["id"])
            if lead.get("good"):
                add(
                    "good_leads",
                    1,
                    source,
                    campaign_id,
                    lead["industry"],
                    lead["created_at"].astimezone(zone).date(),
                )
            funnel[lead["funnel_stage"]] += 1
            add(
                "lead_count",
                1,
                source,
                campaign_id,
                lead["industry"],
                lead["created_at"].astimezone(zone).date(),
            )

    for deal in deal_rows:
        stage, close = deal["stage"], deal["stage_at"]
        if stage == "LOST":
            continue
        industry = leads_by_id.get(deal["lead_id"], {}).get("industry")
        for entry in credits_for_deal(
            touch_groups.get(deal["lead_id"], []),
            close if stage == "WON" else upper,
            deal["amount_minor"],
            query.model,
        ):
            source, campaign_id = (
                (entry.touch.source, entry.touch.campaign_id)
                if entry.touch
                else (None, None)
            )
            if not selected(source, campaign_id, industry):
                continue
            if stage == "OPEN":
                add("pipeline", entry.amount_minor, source, campaign_id, industry)
            if stage == "WON" and close is not None:
                day = close.astimezone(zone).date()
                if close >= lower:
                    won_leads.add(deal["lead_id"])
                    add(
                        "won_revenue",
                        entry.amount_minor,
                        source,
                        campaign_id,
                        industry,
                        day,
                    )
                    add("won_credit", entry.deal_credit, source, campaign_id, industry)
                if entry.touch and campaign_id:
                    month = (
                        entry.touch.occurred_at.astimezone(zone).date().replace(day=1)
                    )
                    cohort_wins[(month, campaign_id)][month_diff(month, day)] += (
                        entry.amount_minor
                    )

    recovery = []
    mature_unrecovered: dict[str, int] = defaultdict(int)
    for (month, campaign_id), spend in sorted(cohort_spend.items()):
        age = month_diff(month, upper.astimezone(zone).date())
        wins = cohort_wins[(month, campaign_id)]
        curve = []
        cumulative = 0
        payback = None
        for elapsed in range(age + 1):
            cumulative += wins.get(elapsed, 0)
            curve.append(money(cumulative))
            if spend > 0 and cumulative >= spend and payback is None:
                payback = elapsed
        channel = by_campaign[campaign_id]["source"]
        if age >= 3 and payback is None:
            mature_unrecovered[channel] += max(0, spend - cumulative)
        recovery.append(
            {
                "month": month.isoformat(),
                "campaign": labels[str(campaign_id)],
                "source": channel,
                "spend": money(spend),
                "cumulative_won_revenue": curve,
                "payback_month": payback,
                "observation_months": age,
                "status": "zero_spend"
                if not spend
                else ("reached" if payback is not None else "not_reached"),
            }
        )

    insights = [
        {
            "channel": source,
            "title": f"{labels.get(source, source)} has unrecovered spend in mature cohorts",
            "estimate": money(exposure),
            "basis": "Spend less attributed booked revenue for each cohort observed at least three months",
            "action": "Review cohort conversion and campaign targeting.",
        }
        for source, exposure in sorted(
            mature_unrecovered.items(), key=lambda item: (-item[1], item[0])
        )
        if exposure > 0
    ]
    return {
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "as_of": upper.isoformat(),
        "currency": actor.currency,
        "model": query.model,
        "breakdown": query.breakdown,
        "lookback_days": LOOKBACK_DAYS,
        "mode": "sample",
        "totals": totals.as_dict(scored),
        "conversion_rate": len(eligible_leads & won_leads) / len(eligible_leads)
        if eligible_leads
        else None,
        "funnel": funnel,
        "groups": [
            {"key": key, "label": labels.get(key, key), **values.as_dict(scored)}
            for key, values in sorted(groups.items())
        ],
        "timeline": [
            {"month": month.isoformat(), **point.as_dict(scored)}
            for month, point in sorted(timeline.items())
        ],
        "unattributed": channel_exposure["unattributed"].as_dict(),
        "cohorts": recovery,
        "insights": insights,
    }
