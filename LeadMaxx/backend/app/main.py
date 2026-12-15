from typing import Literal

import psycopg
from fastapi import FastAPI, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from app.agent_api import router as agent_router
from app.analytics_api import router as analytics_router
from app.crm_api import router as crm_router
from app.guest_demo import router as guest_router
from app.http_policy import http_error, request_policy, validation_error
from app.import_api import router as import_router
from app.lead_api import router as lead_router
from app.learning_api import router as learning_router
from app.mcp_integration import lifespan, mcp_app, resource_metadata
from app.planning_api import router as planning_router
from app.prompt_api import router as prompt_router
from app.sales_api import router as sales_router

app = FastAPI(
    title="LeadMaxx API",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
app.middleware("http")(request_policy)
app.add_exception_handler(HTTPException, http_error)
app.add_exception_handler(RequestValidationError, validation_error)
app.include_router(lead_router)
app.include_router(import_router)
app.include_router(analytics_router)
app.include_router(guest_router)
app.include_router(planning_router)
app.include_router(prompt_router)
app.include_router(crm_router)
app.include_router(sales_router)
app.include_router(agent_router)
app.include_router(learning_router)


class Health(BaseModel):
    status: Literal["ok", "unavailable"]


@app.get("/health/live")
def liveness(response: Response) -> Health:
    response.headers["Cache-Control"] = "no-store"
    return Health(status="ok")


@app.get("/health/ready", responses={503: {"model": Health}})
def readiness(response: Response) -> Health:
    response.headers["Cache-Control"] = "no-store"
    try:
        with psycopg.connect(
            connect_timeout=2, autocommit=True, options="-c statement_timeout=1000"
        ) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(status="unavailable")
    return Health(status="ok")


app.add_api_route(
    "/.well-known/oauth-protected-resource/mcp", resource_metadata, methods=["GET"]
)
app.mount("/", mcp_app)
