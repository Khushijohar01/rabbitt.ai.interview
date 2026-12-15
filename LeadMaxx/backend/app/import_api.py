from hashlib import sha256
from typing import Annotated
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.db import engine
from app.import_formats import MAX_BYTES, SOURCES, InvalidUpload, parse_upload
from app.import_service import audit, commit_rows, workspace_lock
from app.scoring import refresh_scores
from app.security import Actor, require
from app.tables import import_runs

router = APIRouter(prefix="/api/v1")
Importer = Annotated[Actor, Depends(require("imports:write"))]
ConnectorReader = Annotated[Actor, Depends(require("analytics:read"))]
RUN_FIELDS = [
    column
    for column in import_runs.c
    if column.name not in {"rows", "workspace_id", "principal_id", "checksum"}
]


class CommitRequest(BaseModel):
    commit_valid_rows: bool = False


def preview(actor: Actor, filename: str, data: bytes, source: str):
    try:
        rows, errors = parse_upload(
            filename, data, source, actor.currency, actor.timezone
        )
    except InvalidUpload as error:
        raise HTTPException(422, str(error)) from None
    run_id = uuid4()
    with engine().begin() as connection:
        result = (
            connection.execute(
                import_runs.insert()
                .values(
                    id=run_id,
                    source=source,
                    checksum=sha256(data).hexdigest(),
                    workspace_id=actor.workspace_id,
                    principal_id=actor.id,
                    status="preview",
                    rows=rows,
                    errors=errors,
                    counts={"valid": len(rows), "rejected": len(errors)},
                )
                .returning(*RUN_FIELDS)
            )
            .mappings()
            .one()
        )
        audit(connection, actor, "import.preview", run_id, result["counts"])
    return dict(result)


@router.post("/imports/preview", status_code=201)
async def preview_import(
    actor: Importer, file: UploadFile, source: Annotated[str, Form()]
):
    try:
        data = await file.read(MAX_BYTES + 1)
        return await run_in_threadpool(
            preview, actor, file.filename or "", data, source
        )
    finally:
        await file.close()


@router.get("/imports")
def list_imports(actor: Importer):
    with engine().connect() as connection:
        runs = connection.execute(
            sa.select(*RUN_FIELDS)
            .where(
                import_runs.c.workspace_id == actor.workspace_id,
            )
            .order_by(import_runs.c.started_at.desc(), import_runs.c.id)
            .limit(25)
        ).mappings()
        return {"items": [dict(run) for run in runs]}


@router.get("/imports/{run_id}")
def get_import(run_id: UUID, actor: Importer):
    with engine().connect() as connection:
        run = (
            connection.execute(
                sa.select(*RUN_FIELDS).where(
                    import_runs.c.workspace_id == actor.workspace_id,
                    import_runs.c.id == run_id,
                )
            )
            .mappings()
            .one_or_none()
        )
    if run is None:
        raise HTTPException(404, "Import not found")
    return dict(run)


@router.post("/imports/{run_id}/commit")
def commit_import(run_id: UUID, request: CommitRequest, actor: Importer):
    with engine().begin() as connection:
        workspace_lock(connection, actor.workspace_id)
        scope = sa.and_(
            import_runs.c.workspace_id == actor.workspace_id, import_runs.c.id == run_id
        )
        run = (
            connection.execute(sa.select(import_runs).where(scope).with_for_update())
            .mappings()
            .one_or_none()
        )
        if run is None:
            raise HTTPException(404, "Import not found")
        if run["status"] == "committed":
            return {column.name: run[column.name] for column in RUN_FIELDS}
        if not run["rows"] or (run["errors"] and not request.commit_valid_rows):
            raise HTTPException(
                409, "Resolve row errors or explicitly commit the valid rows"
            )
        values = commit_rows(connection, actor, run)
        refresh_scores(connection, actor.workspace_id, changed_only=True)
        result = (
            connection.execute(
                import_runs.update().where(scope).values(values).returning(*RUN_FIELDS)
            )
            .mappings()
            .one()
        )
        return dict(result)


@router.get("/connectors")
def connectors(actor: ConnectorReader):
    with engine().connect() as connection:
        latest = dict(
            connection.execute(
                sa.select(import_runs.c.source, sa.func.max(import_runs.c.finished_at))
                .where(
                    import_runs.c.workspace_id == actor.workspace_id,
                    import_runs.c.status == "committed",
                )
                .group_by(import_runs.c.source)
            ).all()
        )
    return {
        "items": [
            {
                "source": source,
                "name": name,
                "mode": "sample",
                "last_import_at": latest.get(source),
            }
            for source, name in SOURCES.items()
        ]
    }
