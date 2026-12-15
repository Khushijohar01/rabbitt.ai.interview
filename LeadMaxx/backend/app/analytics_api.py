from typing import Annotated

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.analytics import ReportQuery, calculate_report
from app.db import engine
from app.security import Actor, require
from app.tables import campaigns

router = APIRouter(prefix="/api/v1")
Analyst = Annotated[Actor, Depends(require("analytics:read"))]


@router.get("/overview")
@router.get("/attribution")
def report(actor: Analyst, query: Annotated[ReportQuery, Query()], response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return calculate_report(actor, query)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@router.get("/insights")
def insights(
    actor: Analyst, query: Annotated[ReportQuery, Query()], response: Response
):
    result = report(actor, query, response)
    return {
        key: result[key]
        for key in ("currency", "date_from", "date_to", "as_of", "insights")
    }


@router.get("/payback")
def payback(actor: Analyst, query: Annotated[ReportQuery, Query()], response: Response):
    result = report(actor, query, response)
    return {
        key: result[key]
        for key in ("currency", "date_from", "date_to", "as_of", "cohorts")
    }


@router.get("/campaigns")
def report_campaigns(actor: Analyst):
    with engine().connect() as connection:
        rows = connection.execute(
            sa.select(
                campaigns.c.id,
                campaigns.c.name,
                campaigns.c.source,
            )
            .where(campaigns.c.workspace_id == actor.workspace_id)
            .order_by(
                campaigns.c.name,
                campaigns.c.source,
                campaigns.c.id,
            )
            .limit(500)
        ).mappings()
        return {"items": [dict(row) for row in rows]}
