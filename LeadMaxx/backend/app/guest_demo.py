"""Read-only dashboard for the isolated workspace seeded from bundled fixtures."""

import os
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.analytics import ReportQuery, calculate_report
from app.analytics_api import report_campaigns
from app.demo_data import SYNTHETIC_CUTOFF
from app.security import Actor

router = APIRouter(prefix="/api/v1/demo")


def demo_enabled() -> bool:
    return os.getenv("GUEST_DEMO_ENABLED", "false").lower() == "true"


def fixture_actor() -> Actor:
    return Actor(
        id=UUID("2abaee19-9022-4a81-9324-000000000016"),
        workspace_id=UUID("2abaee19-9022-4a81-9324-000000000003"),
        workspace_name="Northstar IT Services (sample data)",
        currency="INR",
        timezone="Asia/Kolkata",
        kind="agent",
        role="analytics_agent",
        sales_actor_id=None,
        scopes=frozenset({"analytics:read"}),
    )


def require_guest_demo() -> Actor:
    if not demo_enabled():
        raise HTTPException(404, "Guest demo unavailable")
    return fixture_actor()


Guest = Annotated[Actor, Depends(require_guest_demo)]


@router.get("/status")
def guest_status():
    return {"enabled": demo_enabled()}


@router.get("/overview")
def guest_overview(actor: Guest, query: Annotated[ReportQuery, Query()]):
    if query.date_from is None:
        query.date_from = date(2026, 1, 1)
    if query.date_to is None:
        query.date_to = SYNTHETIC_CUTOFF.date()
    if query.date_to > SYNTHETIC_CUTOFF.date():
        raise HTTPException(422, "Select a date range within the 2026 sample period.")
    try:
        return calculate_report(actor, query, now=SYNTHETIC_CUTOFF)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@router.get("/campaigns")
def guest_campaigns(actor: Guest):
    return report_campaigns(actor)
