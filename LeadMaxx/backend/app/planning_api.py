from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Response

from app.db import engine
from app.import_service import audit, workspace_lock
from app.planning import Allocation, WhatIf, forecast, recommend
from app.scoring import refresh_scores, score_dict
from app.security import Actor, lead_scope, require
from app.tables import lead_score_history, leads

router = APIRouter(prefix="/api/v1")
LeadReader = Annotated[Actor, Depends(require("leads:read"))]
LeadEditor = Annotated[Actor, Depends(require("leads:write"))]
Planner = Annotated[Actor, Depends(require("planner:read"))]


def read_score(actor: Actor, lead_id: UUID):
    query = (
        sa.select(lead_score_history)
        .join(
            leads,
            sa.and_(
                leads.c.workspace_id == lead_score_history.c.workspace_id,
                leads.c.id == lead_score_history.c.lead_id,
            ),
        )
        .where(
            lead_scope(actor),
            leads.c.id == lead_id,
        )
        .order_by(lead_score_history.c.scored_at.desc(), lead_score_history.c.id)
        .limit(1)
    )
    with engine().connect() as connection:
        row = connection.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Lead or score not found")
    return score_dict(row)


@router.get("/leads/{lead_id}/score")
def score(lead_id: UUID, actor: LeadReader, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return read_score(actor, lead_id)


@router.post("/leads/{lead_id}/rescore")
def rescore(lead_id: UUID, actor: LeadEditor):
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        if not connection.scalar(
            sa.select(leads.c.id).where(lead_scope(actor), leads.c.id == lead_id)
        ):
            raise HTTPException(404, "Lead not found")
        refresh_scores(connection, actor.workspace_id, lead_id=lead_id)
        audit(connection, actor, "lead.rescore", lead_id, {})
    return read_score(actor, lead_id)


@router.post("/planner/what-if")
def what_if(request: WhatIf, actor: Planner):
    try:
        return forecast(actor, request)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@router.post("/planner/recommend")
def allocation(request: Allocation, actor: Planner):
    try:
        return recommend(actor, request)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
