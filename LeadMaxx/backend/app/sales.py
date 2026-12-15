"""Workspace- and actor-scoped verified sales activity."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.dialects.postgresql import distinct_on, insert

from app.analytics import money
from app.db import engine
from app.import_service import audit
from app.security import ASSIGNED_ROLES, Actor, check_permission
from app.tables import (
    actor_daily_costs,
    agent_daily_updates,
    deal_stage_events,
    deals,
    meetings,
    sales_actors,
)


class SalesQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date_from: date | None = None
    date_to: date | None = None
    actor_id: UUID | None = None


class DailyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    date: date
    status: Literal["on_track", "at_risk", "blocked"]
    summary: str = Field(max_length=300)


def sales_performance(actor: Actor, query: SalesQuery) -> dict:
    check_permission(actor, "sales:read")
    zone = ZoneInfo(actor.timezone)
    now = datetime.now(zone)
    start = query.date_from or now.date() - timedelta(days=179)
    end = query.date_to or now.date() + timedelta(days=1)
    if not 0 < (end - start).days <= 366 or end > now.date() + timedelta(days=1):
        raise HTTPException(
            422, "Use a report window of one to 366 days ending by today"
        )
    lower = datetime.combine(start, time.min, zone)
    upper = min(datetime.combine(end, time.min, zone) - timedelta(microseconds=1), now)
    scope = sa.and_(
        sales_actors.c.workspace_id == actor.workspace_id, sales_actors.c.active
    )
    if actor.role in ASSIGNED_ROLES:
        scope = (
            sa.and_(scope, sales_actors.c.id == actor.sales_actor_id)
            if actor.sales_actor_id
            else sa.false()
        )
    if query.actor_id:
        scope = sa.and_(scope, sales_actors.c.id == query.actor_id)
    counters = defaultdict(
        lambda: dict(meetings=0, pipeline=0, revenue=0, cost=0, cost_known=False)
    )
    meeting_days, cost_days = defaultdict(set), defaultdict(set)
    with (
        engine()
        .connect()
        .execution_options(isolation_level="REPEATABLE READ") as connection
    ):
        actors = (
            connection.execute(
                sa.select(
                    sales_actors.c.id,
                    sales_actors.c.name,
                    sales_actors.c.kind,
                )
                .where(scope)
                .order_by(sales_actors.c.name, sales_actors.c.id)
            )
            .mappings()
            .all()
        )
        actor_ids = [row["id"] for row in actors]
        if query.actor_id and not actor_ids:
            raise HTTPException(404, "Sales actor not found")
        held = connection.execute(
            sa.select(meetings.c.actor_id, meetings.c.occurred_at).where(
                meetings.c.workspace_id == actor.workspace_id,
                meetings.c.actor_id.in_(actor_ids),
                meetings.c.status == "held",
                meetings.c.occurred_at.between(lower, upper),
            )
        )
        for actor_id, occurred in held:
            counters[actor_id]["meetings"] += 1
            meeting_days[actor_id].add(occurred.astimezone(zone).date())
        costs = connection.execute(
            sa.select(
                actor_daily_costs.c.actor_id,
                actor_daily_costs.c.date,
                actor_daily_costs.c.amount_minor,
            ).where(
                actor_daily_costs.c.workspace_id == actor.workspace_id,
                actor_daily_costs.c.actor_id.in_(actor_ids),
                actor_daily_costs.c.date >= start,
                actor_daily_costs.c.date <= upper.date(),
            )
        )
        for actor_id, day, amount in costs:
            counters[actor_id]["cost"] += amount
            counters[actor_id]["cost_known"] = True
            cost_days[actor_id].add(day)
        stage_at = (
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
                deal_stage_events.c.workspace_id == actor.workspace_id,
                deal_stage_events.c.occurred_at <= upper,
            )
            .subquery()
        )
        snapshot = connection.execute(
            sa.select(
                deals.c.owner_actor_id,
                deals.c.amount_minor,
                sa.func.coalesce(stage_at.c.stage, "OPEN"),
                stage_at.c.occurred_at,
            )
            .outerjoin(
                stage_at,
                sa.and_(stage_at.c.deal_id == deals.c.id, stage_at.c.position == 1),
            )
            .where(
                deals.c.workspace_id == actor.workspace_id,
                deals.c.owner_actor_id.in_(actor_ids),
                deals.c.currency == actor.currency,
                deals.c.created_at <= upper,
            )
        )
        for owner, amount, stage, stage_time in snapshot:
            if stage == "OPEN":
                counters[owner]["pipeline"] += amount
            elif stage == "WON" and stage_time >= lower:
                counters[owner]["revenue"] += amount
        updates = (
            connection.execute(
                sa.select(
                    agent_daily_updates.c.actor_id,
                    agent_daily_updates.c.date,
                    agent_daily_updates.c.status,
                    agent_daily_updates.c.source,
                    agent_daily_updates.c.summary,
                )
                .where(
                    agent_daily_updates.c.workspace_id == actor.workspace_id,
                    agent_daily_updates.c.actor_id.in_(actor_ids),
                    agent_daily_updates.c.date <= upper.date(),
                )
                .ext(distinct_on(agent_daily_updates.c.actor_id))
                .order_by(
                    agent_daily_updates.c.actor_id,
                    agent_daily_updates.c.date.desc(),
                )
            )
            .mappings()
            .all()
        )
        latest = {row["actor_id"]: dict(row) for row in updates}

    results = []
    for record in actors:
        key = record["id"]
        values = counters[key]
        complete = bool(meeting_days[key]) and meeting_days[key] <= cost_days[key]
        update = latest.get(key)
        results.append(
            {
                **dict(record),
                "held_meetings": values["meetings"],
                "pipeline": money(values["pipeline"]),
                "won_revenue": money(values["revenue"]),
                "observed_cost": money(values["cost"])
                if values["cost_known"]
                else None,
                "cost_per_meeting": money(Decimal(values["cost"]) / values["meetings"])
                if complete
                else None,
                "latest_update": update,
                "report_missing": record["kind"] == "ai"
                and (not update or update["date"] != upper.date()),
            }
        )
    return {
        "currency": actor.currency,
        "date_from": start,
        "date_to": end,
        "items": results,
    }


def record_update(actor: Actor, request: DailyUpdate) -> dict:
    check_permission(actor, "sales:report_own", "agent")
    if actor.sales_actor_id is None:
        raise HTTPException(403, "Active sales actor required")
    today = datetime.now(ZoneInfo(actor.timezone)).date()
    if not today - timedelta(days=31) <= request.date <= today:
        raise HTTPException(422, "Report a date within the last 31 days")
    if any(ord(character) < 32 for character in request.summary):
        raise HTTPException(422, "Use plain text without control characters")
    key = dict(
        workspace_id=actor.workspace_id,
        actor_id=actor.sales_actor_id,
        date=request.date,
    )
    values = dict(
        status=request.status,
        summary=request.summary,
        source="agent",
        reported_at=sa.func.now(),
    )
    with engine().begin() as connection:
        connection.execute(
            insert(agent_daily_updates)
            .values(**key, **values)
            .on_conflict_do_update(
                index_elements=list(agent_daily_updates.primary_key.columns),
                set_=values,
            )
        )
        audit(
            connection,
            actor,
            "sales.daily_update",
            actor.sales_actor_id,
            {"date": request.date.isoformat()},
        )
    return {
        "actor_id": actor.sales_actor_id,
        "date": request.date,
        "status": request.status,
    }
