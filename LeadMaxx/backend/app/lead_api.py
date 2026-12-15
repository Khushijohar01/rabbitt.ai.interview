import csv
import io
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict

from app.db import engine
from app.import_service import audit, workspace_lock
from app.security import Actor, authenticated_actor, lead_scope, require
from app.tables import (
    campaigns,
    companies,
    lead_score_history,
    leads,
    sales_actors,
    touchpoints,
)

router = APIRouter(prefix="/api/v1")
LeadReader = Annotated[Actor, Depends(require("leads:read"))]
LeadExporter = Annotated[Actor, Depends(require("leads:export"))]
LeadEditor = Annotated[Actor, Depends(require("leads:write"))]
Stage = Literal["TOFU", "MOFU", "BOFU"]


class Me(BaseModel):
    id: UUID
    workspace_id: UUID
    workspace_name: str
    role: str
    currency: str
    timezone: str
    permissions: list[str]


class Lead(BaseModel):
    id: UUID
    name: str
    funnel_stage: str
    created_at: datetime
    company_id: UUID | None
    owner_actor_id: UUID | None
    job_title: str | None
    email: str | None


class LeadPage(BaseModel):
    items: list[Lead]
    limit: int
    next_offset: int | None


@router.get("/me")
def me(actor: Annotated[Actor, Depends(authenticated_actor)], response: Response) -> Me:
    response.headers["Cache-Control"] = "no-store"
    if actor.kind != "human":
        raise HTTPException(403, "Permission denied")
    return Me(
        id=actor.id,
        workspace_id=actor.workspace_id,
        workspace_name=actor.workspace_name,
        role=actor.role,
        currency=actor.currency,
        timezone=actor.timezone,
        permissions=sorted(actor.permissions),
    )


def lead_query(
    actor: Actor,
    redact: bool = False,
    search: str = "",
    stage: Stage | None = None,
    good_only: bool = False,
) -> sa.Select:
    query = sa.select(
        leads.c.id,
        sa.literal("Redacted").label("name") if redact else leads.c.name,
        leads.c.funnel_stage,
        leads.c.created_at,
        leads.c.company_id,
        leads.c.owner_actor_id,
        sa.null().label("job_title") if redact else leads.c.job_title,
        sa.null().label("email") if redact else leads.c.normalized_email.label("email"),
    ).where(lead_scope(actor))
    if search and not redact:
        query = query.where(
            sa.or_(
                leads.c.name.icontains(search, autoescape=True),
                leads.c.normalized_email.icontains(search, autoescape=True),
            )
        )
    if stage is not None:
        query = query.where(leads.c.funnel_stage == stage)
    if good_only:
        latest = (
            sa.select(lead_score_history.c.good)
            .where(
                lead_score_history.c.workspace_id == actor.workspace_id,
                lead_score_history.c.lead_id == leads.c.id,
            )
            .order_by(lead_score_history.c.scored_at.desc(), lead_score_history.c.id)
            .limit(1)
            .scalar_subquery()
        )
        query = query.where(latest.is_(True))
    return query


@router.get("/leads")
def list_leads(
    actor: LeadReader,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
    search: Annotated[str, Query(max_length=100)] = "",
    stage: Stage | None = None,
) -> LeadPage:
    response.headers["Cache-Control"] = "no-store"
    return read_leads(actor, limit, offset, search, stage)


def read_leads(
    actor: Actor,
    limit: int,
    offset: int,
    search: str = "",
    stage: Stage | None = None,
    good_only: bool = False,
) -> LeadPage:
    query = (
        lead_query(
            actor,
            redact=actor.kind == "agent",
            search=search,
            stage=stage,
            good_only=good_only,
        )
        .order_by(leads.c.created_at.desc(), leads.c.id)
        .limit(limit + 1)
        .offset(offset)
    )
    with engine().connect() as connection:
        rows = connection.execute(query).mappings().all()
    return LeadPage(
        items=[Lead.model_validate(row) for row in rows[:limit]],
        limit=limit,
        next_offset=offset + limit
        if len(rows) > limit and offset + limit <= 10_000
        else None,
    )


def spreadsheet_value(value: object) -> str:
    string = "" if value is None else str(value)
    if string.lstrip().startswith(("=", "+", "-", "@")) or string.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + string
    return string


@router.get("/leads/export")
def export_leads(
    actor: LeadExporter,
    search: Annotated[str, Query(max_length=100)] = "",
    stage: Stage | None = None,
) -> Response:
    query = (
        lead_query(actor, search=search, stage=stage)
        .order_by(leads.c.created_at.desc(), leads.c.id)
        .limit(10_001)
    )
    with engine().connect() as connection:
        rows = connection.execute(query).mappings().all()
    if len(rows) > 10_000:
        raise HTTPException(422, "Narrow the export filters to at most 10,000 leads")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    columns = ("id", "name", "email", "funnel_stage", "job_title", "created_at")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([spreadsheet_value(row[column]) for column in columns])
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="leadmaxx-leads.csv"',
        },
    )


class LeadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    funnel_stage: Stage | None = None
    owner_actor_id: UUID | None = None


@router.patch("/leads/{lead_id}")
def update_lead(lead_id: UUID, patch: LeadUpdate, actor: LeadEditor):
    if not patch.model_fields_set or (
        "funnel_stage" in patch.model_fields_set and patch.funnel_stage is None
    ):
        raise HTTPException(422, "Provide a funnel stage or owner change")
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        values = patch.model_dump(exclude_unset=True)
        if patch.funnel_stage is not None:
            values["funnel_override"] = True
        if patch.owner_actor_id is not None and not connection.scalar(
            sa.select(sales_actors.c.id).where(
                sales_actors.c.workspace_id == actor.workspace_id,
                sales_actors.c.id == patch.owner_actor_id,
                sales_actors.c.active.is_(True),
            )
        ):
            raise HTTPException(404, "Sales actor not found")
        changed = (
            connection.execute(
                leads.update()
                .where(
                    lead_scope(actor),
                    leads.c.id == lead_id,
                )
                .values(**values, updated_at=sa.func.now())
                .returning(
                    leads.c.id,
                    leads.c.funnel_stage,
                    leads.c.owner_actor_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if changed is None:
            raise HTTPException(404, "Lead not found")
        audit(
            connection,
            actor,
            "lead.update",
            lead_id,
            {"fields": sorted(patch.model_fields_set)},
        )
        return dict(changed)


@router.get("/leads/{lead_id}")
def get_lead(lead_id: UUID, actor: LeadReader, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with engine().connect() as connection:
        row = (
            connection.execute(lead_query(actor).where(leads.c.id == lead_id))
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise HTTPException(404, "Lead not found")
        company = (
            connection.execute(
                sa.select(
                    companies.c.name,
                    companies.c.normalized_domain,
                    companies.c.industry,
                    companies.c.size_band,
                    companies.c.enrichment_source,
                ).where(
                    companies.c.workspace_id == actor.workspace_id,
                    companies.c.id == row["company_id"],
                )
            )
            .mappings()
            .one_or_none()
        )
        timeline = (
            connection.execute(
                sa.select(
                    touchpoints.c.id,
                    touchpoints.c.source,
                    touchpoints.c.occurred_at,
                    touchpoints.c.event_type,
                    campaigns.c.name.label("campaign"),
                    campaigns.c.channel_type,
                )
                .select_from(
                    touchpoints.outerjoin(
                        campaigns,
                        sa.and_(
                            campaigns.c.workspace_id == touchpoints.c.workspace_id,
                            campaigns.c.id == touchpoints.c.campaign_id,
                        ),
                    )
                )
                .where(
                    touchpoints.c.workspace_id == actor.workspace_id,
                    touchpoints.c.lead_id == lead_id,
                )
                .order_by(touchpoints.c.occurred_at.desc(), touchpoints.c.id)
                .limit(100)
            )
            .mappings()
            .all()
        )
    return {
        **dict(row),
        "company": dict(company) if company else None,
        "touchpoints": [dict(touch) for touch in timeline],
    }
