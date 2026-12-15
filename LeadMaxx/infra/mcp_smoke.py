"""Independent SDK client against the real local OIDC and MCP HTTP endpoints."""
import asyncio
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

settings = dict(
    line.split("=", 1)
    for line in Path(".env").read_text().splitlines()
    if line and not line.startswith("#") and "=" in line
)
BASE = os.getenv("APP_PUBLIC_URL", settings.get("APP_PUBLIC_URL", "http://localhost:3000"))
RESOURCE = f"{BASE}/mcp"
ISSUER = f"{BASE}/identity/realms/leadmaxx"
SCOPES = {"analytics": "DEMO_ANALYTICS_SECRET", "crm": "DEMO_CRM_SECRET", "sales": "DEMO_SALES_SECRET"}


async def token(client, kind, for_mcp=False):
    form = {
        "grant_type": "client_credentials", "client_id": f"leadmaxx-{kind}",
        "client_secret": settings[SCOPES[kind]],
    }
    if for_mcp:
        form["scope"] = "mcp"
    response = await client.post(f"{ISSUER}/protocol/openid-connect/token", data=form)
    assert response.is_success, response.status_code
    return {"Authorization": "Bearer " + response.json()["access_token"]}


async def session_calls():
    async with httpx.AsyncClient(trust_env=False, timeout=12) as client:
        discovery = await client.get(f"{BASE}/.well-known/oauth-protected-resource/mcp")
        assert discovery.status_code == 200 and discovery.json()["resource"] == RESOURCE
        assert discovery.json()["authorization_servers"] == [ISSUER]
        for headers in ({}, {"Authorization": "Bearer invalid"}, await token(client, "analytics")):
            response = await client.get(RESOURCE, headers=headers)
            assert response.status_code == 401, response.status_code
            assert "resource_metadata=" in response.headers["www-authenticate"]
        analytics_headers = await token(client, "analytics", for_mcp=True)
        malicious_origin = await client.post(RESOURCE, headers={**analytics_headers, "Origin": "https://untrusted.example"}, json={})
        assert malicious_origin.status_code == 403, malicious_origin.status_code
        push_request = {"lead_id": str(uuid4()), "approval_id": str(uuid4()), "idempotency_key": str(uuid4())}

        async with httpx.AsyncClient(headers=analytics_headers, trust_env=False, timeout=12) as transport:
            async with streamable_http_client(RESOURCE, http_client=transport, terminate_on_close=False) as streams:
                async with ClientSession(streams[0], streams[1]) as session:
                    await session.initialize()
                    names = {tool.name for tool in (await session.list_tools()).tools}
                    assert {"get_leads", "attribution_report", "what_if", "push_to_crm"} <= names

                    for name, args, path, method in [
                        ("get_leads", {"limit": 2, "good_only": True}, "/agent/v1/leads", "GET"),
                        ("attribution_report", {"model": "multi_touch"}, "/agent/v1/attribution", "GET"),
                        ("what_if", {"channel": "linkedin_ads", "currency": "INR", "additional_budget": "100000.00"}, "/agent/v1/planner/what-if", "POST"),
                    ]:
                        result = await session.call_tool(name, args)
                        assert not result.isError and result.structuredContent is not None, (name, result.isError, result.content[:1])
                        if method == "GET":
                            response = await client.get(f"{BASE}{path}", headers=analytics_headers, params=args)
                        else:
                            response = await client.post(f"{BASE}{path}", headers=analytics_headers, json=args)
                        assert response.status_code == 200, response.status_code
                        expected = response.json()
                        actual = result.structuredContent
                        if name == "attribution_report":
                            assert actual["totals"] == expected["totals"]
                            assert actual["groups"] == expected["groups"]
                        else:
                            assert actual == expected
                        if name == "get_leads":
                            assert len(actual["items"]) == 2
                            assert all(row["name"] == "Redacted" and row["email"] is None for row in actual["items"])
                    denied = await session.call_tool("push_to_crm", push_request)
                    assert denied.isError
        assert (await client.post(f"{BASE}/agent/v1/crm/push", headers=analytics_headers, json=push_request)).status_code == 403

        sales_headers = await token(client, "sales")
        day = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
        update = {"date": day, "status": "on_track", "summary": "Synthetic local reporting check."}
        url = f"{BASE}/agent/v1/sales/daily-update"
        assert (await client.post(url, headers=analytics_headers, json=update)).status_code == 403
        assert (await client.post(url, headers=sales_headers, json={**update, "actor_id": str(uuid4())})).status_code == 422
        first = await client.post(url, headers=sales_headers, json=update)
        repeated = await client.post(url, headers=sales_headers, json=update)
        assert first.status_code == 200 and first.json() == repeated.json()
        scoreboard = await client.get(f"{BASE}/agent/v1/sales/scoreboard", headers=sales_headers)
        assert scoreboard.status_code == 200
        assert len(scoreboard.json()["items"]) == 1
        assert scoreboard.json()["items"][0]["latest_update"]["source"] == "agent"

    print("Independent MCP discovery, read tools, JSON parity, audience and origin checks, denied writes, and own daily report passed.")


asyncio.run(session_calls())
