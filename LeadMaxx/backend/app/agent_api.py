"""Agent JSON with the same policy and services used by MCP."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.analytics import ReportQuery, calculate_report
from app.crm import enqueue_push
from app.crm_api import PushRequest
from app.db import engine
from app.import_service import audit
from app.lead_api import read_leads
from app.planning import WhatIf, forecast
from app.planning_api import read_score
from app.sales import DailyUpdate, SalesQuery, record_update, sales_performance
from app.security import Actor, authenticated_actor, check_permission

router = APIRouter(prefix="/agent/v1")
Agent = Annotated[Actor, Depends(authenticated_actor)]


def authorize_agent(actor: Actor, permission: str, action: str) -> None:
    try:
        check_permission(actor, permission, "agent")
    except HTTPException:
        if actor.kind == "agent":
            with engine().begin() as connection:
                audit(
                    connection,
                    actor,
                    action,
                    actor.id,
                    {"permission": permission},
                    outcome="denied",
                )
        raise
    with engine().begin() as connection:
        audit(connection, actor, action, actor.id, {"permission": permission})


def agent_leads(actor: Actor, good_only: bool, limit: int, offset: int):
    authorize_agent(actor, "leads:read", "agent.leads")
    return read_leads(actor, limit, offset, good_only=good_only)


def agent_score(actor: Actor, lead_id: UUID):
    authorize_agent(actor, "leads:read", "agent.score")
    return read_score(actor, lead_id)


def agent_report(actor: Actor, query: ReportQuery):
    authorize_agent(actor, "analytics:read", "agent.attribution")
    try:
        return calculate_report(actor, query)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def agent_insights(actor: Actor, query: ReportQuery):
    result = agent_report(actor, query)
    return {
        key: result[key]
        for key in ("currency", "date_from", "date_to", "as_of", "insights")
    }


def agent_plan(actor: Actor, request: WhatIf):
    authorize_agent(actor, "planner:read", "agent.what_if")
    try:
        return forecast(actor, request)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def agent_push(actor: Actor, request: PushRequest):
    authorize_agent(actor, "crm:write", "agent.crm_push")
    return enqueue_push(
        actor, request.lead_id, request.approval_id, request.idempotency_key
    )


def agent_sales(actor: Actor, query: SalesQuery):
    authorize_agent(actor, "sales:read", "agent.sales")
    return sales_performance(actor, query)


def agent_daily(actor: Actor, request: DailyUpdate):
    authorize_agent(actor, "sales:report_own", "agent.daily_report")
    return record_update(actor, request)


@router.get("/leads")
def list_leads(
    actor: Agent,
    response: Response,
    good_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
):
    response.headers["Cache-Control"] = "no-store"
    return agent_leads(actor, good_only, limit, offset)


@router.get("/leads/{lead_id}/score")
def score(actor: Agent, lead_id: UUID, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return agent_score(actor, lead_id)


@router.get("/attribution")
def attribution(
    actor: Agent, query: Annotated[ReportQuery, Query()], response: Response
):
    response.headers["Cache-Control"] = "no-store"
    return agent_report(actor, query)


@router.get("/insights")
def insights(actor: Agent, query: Annotated[ReportQuery, Query()], response: Response):
    response.headers["Cache-Control"] = "no-store"
    return agent_insights(actor, query)


@router.post("/planner/what-if")
def what_if(actor: Agent, request: WhatIf):
    return agent_plan(actor, request)


@router.post("/crm/push", status_code=202)
def push(actor: Agent, request: PushRequest):
    return agent_push(actor, request)


@router.get("/sales/scoreboard")
def scoreboard(actor: Agent, query: Annotated[SalesQuery, Query()], response: Response):
    response.headers["Cache-Control"] = "no-store"
    return agent_sales(actor, query)


@router.post("/sales/daily-update")
def daily(actor: Agent, request: DailyUpdate):
    return agent_daily(actor, request)
