"""Exercise prompt-to-dashboard over ASGI with real PostgreSQL and mocked provider HTTP."""
import asyncio
import json
from io import BytesIO
from secrets import token_hex
from unittest.mock import patch
from uuid import UUID

import httpx

from app import prompts
from app.main import app
from app.security import Actor, authenticated_actor

secret = token_hex(24)
cro = Actor(
    UUID("2abaee19-9022-4a81-9324-000000000010"),
    UUID("2abaee19-9022-4a81-9324-000000000001"),
    "Northstar IT Services (demo)", "INR", "Asia/Kolkata", "human", "cro", None, frozenset(),
)

def mocked_provider(request, timeout):
    assert timeout == 8 and request.get_header("Authorization") == f"Bearer {secret}"
    packet = json.loads(request.data)
    assert packet["response_format"]["json_schema"]["strict"]
    intent = {
        "kind": "report", "period": "explicit", "date_from": "2026-05-01", "date_to": "2026-12-01",
        "breakdown": "channel", "metric": "spend", "comparison_metric": "won_revenue",
        "attribution_model": "multi_touch", "comparison_model": None, "channels": [],
        "chart": "bar", "budget": None, "clarification": None,
    }
    return BytesIO(json.dumps({"choices": [{"message": {"content": json.dumps(intent)}}]}).encode())

async def check():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost:3000") as client:
        assert (await client.post("/api/v1/prompts/dashboard", json={"prompt": "Compare spend and revenue"})).status_code == 401
        app.dependency_overrides[authenticated_actor] = lambda: cro
        try:
            marker = "user-payload-that-must-not-echo"
            rejected = await client.post("/api/v1/prompts/dashboard", json={
                "prompt": "Compare spend and revenue", marker: marker,
            })
            assert rejected.status_code == 422 and marker not in rejected.text
            assert rejected.json()["request_id"] == rejected.headers["x-request-id"]
            with patch.dict("os.environ", {"LLM_MODE": "live", "LLM_API_KEY": secret}), patch.object(prompts, "urlopen", mocked_provider):
                chart = await client.post("/api/v1/prompts/dashboard", json={
                    "prompt": "Compare spend and booked revenue by channel from May through November."
                })
            report = await client.get("/api/v1/attribution", params={
                "model": "multi_touch", "date_from": "2026-05-01", "date_to": "2026-12-01"
            })
            assert chart.status_code == 200 and report.status_code == 200
            chart_rows = chart.json()["rows"]
            expected = [
                {"label": item["label"], "spend": item["spend"], "won_revenue": item["won_revenue"]}
                for item in report.json()["groups"]
            ]
            assert expected and chart_rows == expected
            assert chart.headers.get("x-request-id") and chart.headers.get("cache-control") == "no-store"
        finally:
            app.dependency_overrides.clear()

asyncio.run(check())
print("Mock LLM HTTP produced a real PostgreSQL-backed chart matching the equivalent report.")
