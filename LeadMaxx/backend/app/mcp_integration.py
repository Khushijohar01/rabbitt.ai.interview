import os
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from leadmaxx_mcp.server import build_mcp
from mcp.server.auth.provider import AccessToken
from pydantic import ValidationError

from app.agent_api import (
    agent_daily,
    agent_insights,
    agent_leads,
    agent_plan,
    agent_push,
    agent_report,
    agent_sales,
    agent_score,
)
from app.analytics import ReportQuery
from app.crm_api import PushRequest
from app.planning import WhatIf
from app.sales import DailyUpdate, SalesQuery
from app.security import actor_for_token

RESOURCE = os.getenv("MCP_RESOURCE_URL", "http://localhost:3000/mcp")
ISSUER = os.getenv("OIDC_ISSUER", "http://localhost:3000/identity/realms/leadmaxx")


class LeadMaxxVerifier:
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            actor = await run_in_threadpool(actor_for_token, token, RESOURCE)
        except HTTPException:
            return None
        if actor.kind != "agent" or "mcp" not in actor.scopes:
            return None
        return AccessToken(
            token=token,
            client_id=str(actor.id),
            subject=str(actor.id),
            scopes=sorted({"leadmaxx", "mcp", *actor.permissions}),
            resource=RESOURCE,
        )


def invoke(name: str, token: str, **arguments) -> dict:
    try:
        actor = actor_for_token(token, RESOURCE)
        if actor.kind != "agent" or "mcp" not in actor.scopes:
            raise HTTPException(403, "Permission denied")
        match name:
            case "get_leads":
                result = agent_leads(actor, **arguments)
            case "get_lead_score":
                result = agent_score(actor, UUID(arguments["lead_id"]))
            case "attribution_report":
                result = agent_report(actor, ReportQuery.model_validate(arguments))
            case "get_insights":
                result = agent_insights(actor, ReportQuery.model_validate(arguments))
            case "what_if":
                result = agent_plan(actor, WhatIf.model_validate(arguments))
            case "push_to_crm":
                result = agent_push(actor, PushRequest.model_validate(arguments))
            case "get_sales_performance":
                result = agent_sales(actor, SalesQuery.model_validate(arguments))
            case "report_daily_update":
                result = agent_daily(actor, DailyUpdate.model_validate(arguments))
            case _:
                raise ValueError("Tool is unavailable")
        return jsonable_encoder(result)
    except HTTPException as error:
        raise ValueError(str(error.detail)) from None
    except (ValidationError, ValueError):
        raise ValueError("Invalid tool arguments") from None


mcp = build_mcp(ISSUER, RESOURCE, LeadMaxxVerifier(), invoke)
mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(_application: FastAPI):
    async with mcp.session_manager.run():
        yield


def resource_metadata():
    return {
        "resource": RESOURCE,
        "authorization_servers": [ISSUER],
        "bearer_methods_supported": ["header"],
        "scopes_supported": [
            "leadmaxx",
            "mcp",
            "leads:read",
            "analytics:read",
            "planner:read",
            "crm:write",
            "sales:read",
            "sales:report_own",
        ],
    }
