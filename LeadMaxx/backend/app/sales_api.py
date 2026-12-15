from typing import Annotated

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query, Response

from app.db import engine
from app.sales import DailyUpdate, SalesQuery, record_update, sales_performance
from app.security import Actor, require
from app.tables import sales_actors

router = APIRouter(prefix="/api/v1")
SalesReader = Annotated[Actor, Depends(require("sales:read"))]
Reporter = Annotated[Actor, Depends(require("sales:report_own", "agent"))]


@router.get("/sales/scoreboard")
def scoreboard(
    actor: SalesReader, query: Annotated[SalesQuery, Query()], response: Response
):
    response.headers["Cache-Control"] = "no-store"
    return sales_performance(actor, query)


@router.post("/sales/agent-updates")
def daily_update(request: DailyUpdate, actor: Reporter):
    return record_update(actor, request)


@router.get("/sales/actors")
def assignable_actors(actor: Annotated[Actor, Depends(require("leads:write"))]):
    with engine().connect() as connection:
        rows = connection.execute(
            sa.select(sales_actors.c.id, sales_actors.c.name, sales_actors.c.kind)
            .where(
                sales_actors.c.workspace_id == actor.workspace_id,
                sales_actors.c.active.is_(True),
            )
            .order_by(sales_actors.c.name)
        ).mappings()
        return {"items": [dict(row) for row in rows]}
