from typing import Annotated, Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from app.crm import create_approval, enqueue_pull, enqueue_push, public_job
from app.db import engine
from app.security import Actor, require
from app.tables import audit_events, crm_jobs

router = APIRouter(prefix="/api/v1")
Approver = Annotated[Actor, Depends(require("approvals:write"))]
Pusher = Annotated[Actor, Depends(require("crm:write"))]
Syncer = Annotated[Actor, Depends(require("crm:sync"))]


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["crm.push"]
    lead_id: UUID


class PushRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lead_id: UUID
    approval_id: UUID
    idempotency_key: UUID


class PullRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idempotency_key: UUID
    after: str | None = Field(default=None, max_length=250)


@router.post("/approvals", status_code=201)
def approve(request: ApprovalRequest, actor: Approver):
    return create_approval(actor, request.lead_id)


@router.post("/crm/push", status_code=202)
def push(request: PushRequest, actor: Pusher):
    return enqueue_push(
        actor, request.lead_id, request.approval_id, request.idempotency_key
    )


@router.post("/crm/sync", status_code=202)
def sync(request: PullRequest, actor: Syncer):
    return enqueue_pull(actor, request.idempotency_key, request.after)


@router.get("/crm/jobs")
def jobs(actor: Syncer, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with engine().connect() as connection:
        rows = connection.execute(
            sa.select(crm_jobs)
            .where(
                crm_jobs.c.workspace_id == actor.workspace_id,
            )
            .order_by(crm_jobs.c.created_at.desc(), crm_jobs.c.id)
            .limit(50)
        ).mappings()
        return {"items": [public_job(row) for row in rows]}


@router.get("/audit")
def audit_feed(
    actor: Annotated[Actor, Depends(require("audit:read"))],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
):
    with engine().connect() as connection:
        rows = (
            connection.execute(
                sa.select(
                    audit_events.c.id,
                    audit_events.c.action,
                    audit_events.c.outcome,
                    audit_events.c.occurred_at,
                    audit_events.c.principal_id,
                )
                .where(audit_events.c.workspace_id == actor.workspace_id)
                .order_by(
                    audit_events.c.occurred_at.desc(),
                    audit_events.c.id,
                )
                .limit(limit + 1)
                .offset(offset)
            )
            .mappings()
            .all()
        )
    return {
        "items": [dict(row) for row in rows[:limit]],
        "next_offset": offset + limit
        if len(rows) > limit and offset + limit <= 10_000
        else None,
    }
