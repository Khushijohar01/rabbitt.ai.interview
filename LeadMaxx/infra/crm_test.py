"""Exercise the real Postgres approval and worker flows using a fake HubSpot HTTP transport."""
from datetime import UTC, datetime, timedelta
from io import BytesIO
from json import dumps, loads
from secrets import token_hex
from unittest.mock import patch
from urllib.error import HTTPError
from uuid import uuid4

import sqlalchemy as sa
from fastapi import HTTPException

from app import hubspot
from app.crm import create_approval, enqueue_pull, enqueue_push, process_job
from app.db import engine
from app.security import Actor
from app.tables import crm_contacts, crm_jobs, deal_stage_events, deals, leads, principals, workspaces

workspace, principal, lead_id, another_lead = uuid4(), uuid4(), uuid4(), uuid4()
actor = Actor(principal, workspace, "CRM mock workspace", "INR", "UTC", "human", "cro", None, frozenset())
now = datetime.now(UTC)
from app.scoring import active_model
from app.tables import lead_score_history

with engine().begin() as connection:
    connection.execute(workspaces.insert().values(id=workspace, name=actor.workspace_name, currency="INR", timezone="UTC"))
    connection.execute(principals.insert().values(
        id=principal, workspace_id=workspace, issuer="https://identity.example", subject=str(principal),
        kind="human", role="cro",
    ))
    connection.execute(leads.insert().values([
        dict(id=lead_id, workspace_id=workspace, name="Synthetic CRM Buyer", normalized_email="crm-buyer@example.com", funnel_stage="BOFU"),
        dict(id=another_lead, workspace_id=workspace, name="Synthetic Test Buyer", normalized_email="other-buyer@example.com", funnel_stage="BOFU"),
    ]))
    model = active_model(connection, workspace)
    for lead in (lead_id, another_lead):
        connection.execute(lead_score_history.insert().values(
            id=uuid4(), workspace_id=workspace, lead_id=lead, model_version_id=model["id"],
            score=90, good=True, factors={"fit": 25, "intent": 20}, feature_snapshot={"values": {}, "missing": []},
            scored_at=now,
        ))

auth = create_approval(actor, lead_id)
key = uuid4()
test_secret = token_hex(16)
calls = []
closed = datetime(2026, 10, 6, tzinfo=UTC)

def fake_http(request, timeout):
    assert timeout == 12
    assert request.get_header("Authorization") == f"Bearer {test_secret}"
    url = request.full_url
    calls.append(url)
    if "idProperty=email" in url:
        raise HTTPError(url, 404, "", {}, None)
    if url.endswith("/batch/upsert"):
        payload = loads(request.data)["inputs"][0]
        assert payload["idProperty"] == "leadmaxx_key"
        assert payload["properties"]["leadmaxx_score"] == "90"
        if sum(item.endswith("/batch/upsert") for item in calls) == 1:
            raise HTTPError(url, 429, "", {"Retry-After": "1"}, None)
        return BytesIO(dumps({"status": "COMPLETE", "results": [{"id": "74001"}]}).encode())
    if url.endswith("/pipelines/deals"):
        return BytesIO(dumps({"results": [{"stages": [
            {"id": "stage_won", "metadata": {"isClosed": "true", "probability": "1"}},
            {"id": "stage_lost", "metadata": {"isClosed": "true", "probability": "0"}},
        ]}]}).encode())
    if "/crm/v3/objects/deals?" in url:
        properties = {
            "dealstage": "stage_won", "amount": "190000.25", "deal_currency_code": "INR",
            "createdate": (closed - timedelta(days=15)).isoformat(),
            "closedate": closed.isoformat(), "hs_lastmodifieddate": closed.isoformat(),
        }
        return BytesIO(dumps({"results": [{
            "id": "84005", "properties": properties,
            "associations": {"contacts": {"results": [{"id": "74001"}]}},
        }]}).encode())
    raise AssertionError("Unexpected provider route")

with patch.dict("os.environ", {"HUBSPOT_MODE": "live", "HUBSPOT_ACCESS_TOKEN": test_secret, "HUBSPOT_CURRENCY": "INR"}), patch.object(hubspot, "urlopen", fake_http):
    try:
        enqueue_push(actor, another_lead, auth["id"], uuid4())
    except HTTPException as error:
        assert error.status_code == 403
    else:
        raise AssertionError("Mismatched approval was accepted")
    job = enqueue_push(actor, lead_id, auth["id"], key)
    assert enqueue_push(actor, lead_id, auth["id"], key)["id"] == job["id"]
    try:
        enqueue_push(actor, lead_id, auth["id"], uuid4())
    except HTTPException as error:
        assert error.status_code == 403
    else:
        raise AssertionError("Consumed approval was reusable")
    assert process_job()
    with engine().begin() as connection:
        assert connection.scalar(sa.select(crm_jobs.c.status).where(crm_jobs.c.id == job["id"])) == "retry"
        connection.execute(crm_jobs.update().where(crm_jobs.c.id == job["id"]).values(next_retry_at=sa.func.now()))
    assert process_job()
    with engine().connect() as connection:
        assert connection.scalar(sa.select(crm_contacts.c.external_contact_id).where(crm_contacts.c.workspace_id == workspace)) == "74001"
        assert connection.scalar(sa.select(crm_jobs.c.status).where(crm_jobs.c.id == job["id"])) == "succeeded"
    for _ in range(2):
        enqueue_pull(actor, uuid4(), None)
        assert process_job()
    with engine().connect() as connection:
        deals_result = connection.execute(sa.select(deals.c.stage, deals.c.amount_minor).where(deals.c.workspace_id == workspace)).all()
        events = connection.execute(sa.select(deal_stage_events.c.stage).where(deal_stage_events.c.workspace_id == workspace)).all()
    assert deals_result == [("WON", 19000025)] and events == [("WON",)]

print("Mock HubSpot HTTP: approvals, duplicate protection, 429 retry, contact mapping and repeat outcome sync passed.")
