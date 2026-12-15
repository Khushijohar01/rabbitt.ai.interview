from datetime import date
from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from app.db import engine
from app.learning import evaluate_workspace, latest_skill, switch_version
from app.security import Actor, require
from app.tables import model_versions

router = APIRouter(prefix="/api/v1/learning")
Learner = Annotated[Actor, Depends(require("learning:write"))]


class LearnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    as_of: date | None = None


@router.post("/runs", status_code=201)
def evaluate(request: LearnRequest, actor: Learner):
    try:
        return evaluate_workspace(actor, request.as_of)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@router.get("/versions")
def versions(actor: Learner):
    with engine().connect() as connection:
        rows = (
            connection.execute(
                sa.select(
                    model_versions.c.id,
                    model_versions.c.model_type,
                    model_versions.c.status,
                    model_versions.c.created_at,
                    model_versions.c.metrics,
                )
                .where(
                    model_versions.c.workspace_id == actor.workspace_id,
                )
                .order_by(model_versions.c.created_at.desc(), model_versions.c.id)
                .limit(50)
            )
            .mappings()
            .all()
        )
    return {"items": [dict(row) for row in rows]}


@router.post("/versions/{version_id}/promote")
def promote(version_id: UUID, actor: Learner):
    return switch_version(actor, version_id)


@router.post("/versions/{version_id}/rollback")
def rollback(version_id: UUID, actor: Learner):
    return switch_version(actor, version_id, rollback=True)


@router.get("/skill")
def skill(actor: Learner):
    row = latest_skill(actor.workspace_id)
    if row is None:
        raise HTTPException(404, "No learning evaluation is available")
    return Response(
        row.skill_content,
        media_type="text/markdown",
        headers={
            "Content-Disposition": 'attachment; filename="skill.md"',
            "Cache-Control": "no-store",
            "ETag": f'"{row.skill_hash}"',
        },
    )
