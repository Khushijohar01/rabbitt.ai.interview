from datetime import date
from uuid import UUID

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app import prompts
from app.prompts import (
    DashboardIntent,
    PromptUnavailable,
    execute_dashboard,
    provider_intent,
    redact_prompt,
)
from app.security import Actor

INTENT = {
    "kind": "report",
    "period": "last_quarter",
    "date_from": None,
    "date_to": None,
    "breakdown": "industry",
    "metric": "cost_per_good_lead",
    "comparison_metric": None,
    "attribution_model": "first_touch",
    "comparison_model": None,
    "channels": [],
    "chart": "bar",
    "budget": None,
    "clarification": None,
}


def principal(role="cro"):
    return Actor(
        UUID(int=1), UUID(int=2), "Demo", "INR", "UTC", "human", role, None, frozenset()
    )


def test_unsupported_fields_and_operations_are_rejected():
    for fields in [{"sql": "SELECT 1"}, {"kind": "crm_write"}, {"metric": "all_data"}]:
        with pytest.raises(ValidationError):
            DashboardIntent.model_validate({**INTENT, **fields})
    assert "tester@example.com" not in redact_prompt(
        "Email tester@example.com for the report"
    )
    assert "sk-1234567890123456" not in redact_prompt("Here is sk-1234567890123456")


def test_prompt_report_uses_same_dashboard_output(monkeypatch):
    def report(actor, query):
        assert actor.workspace_id == UUID(int=2)
        assert query.date_from == date(2026, 7, 1) and query.date_to == date(
            2026, 10, 1
        )
        return {
            "groups": [
                {"key": "health", "label": "Healthcare", "cost_per_good_lead": "220.50"}
            ],
            "currency": "INR",
            "date_from": "2026-07-01",
            "date_to": "2026-10-01",
            "as_of": "2026-09-30T23:59:59+00:00",
            "model": "first_touch",
            "mode": "sample",
        }

    monkeypatch.setattr(prompts, "calculate_report", report)
    result = execute_dashboard(
        principal(), DashboardIntent.model_validate(INTENT), date(2026, 12, 1)
    )
    assert result["rows"] == [{"label": "Healthcare", "cost_per_good_lead": "220.50"}]


def test_roles_are_checked_before_provider_and_before_what_if(monkeypatch):
    monkeypatch.setattr(
        prompts,
        "provider_intent",
        lambda *_: pytest.fail("Provider should not be called"),
    )
    with pytest.raises(HTTPException) as error:
        prompts.run_prompt(principal("sales_rep"), "Show customer revenue")
    assert error.value.status_code == 403
    what_if = DashboardIntent.model_validate(
        {**INTENT, "kind": "what_if", "channels": ["google_ads"], "budget": "1000"}
    )
    with pytest.raises(HTTPException) as error:
        execute_dashboard(principal("marketing_ops"), what_if, date(2026, 12, 1))
    assert error.value.status_code == 403


def test_provider_reports_missing_configuration(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(PromptUnavailable, match="Configure"):
        provider_intent("Compare spend and revenue", date(2026, 12, 1), "INR")


def test_provider_strict_schema_and_bounded_retry(monkeypatch):
    import io
    import json
    import secrets
    from urllib.error import HTTPError

    test_key = secrets.token_hex(16)
    monkeypatch.setenv("LLM_MODE", "live")
    monkeypatch.setenv("LLM_API_KEY", test_key)
    monkeypatch.setattr(prompts, "sleep", lambda _: None)
    seen = []

    def stub(request, timeout):
        assert timeout == 8
        assert request.full_url == prompts.PROVIDER_URL
        assert request.get_header("Authorization") == f"Bearer {test_key}"
        body = json.loads(request.data)
        assert body["response_format"]["json_schema"]["strict"] is True
        assert "agent@example.com" not in body["messages"][-1]["content"]
        seen.append(body)
        if len(seen) == 1:
            raise HTTPError(request.full_url, 429, "", {"Retry-After": "1"}, None)
        return io.BytesIO(
            json.dumps(
                {"choices": [{"message": {"content": json.dumps(INTENT)}}]}
            ).encode()
        )

    monkeypatch.setattr(prompts, "urlopen", stub)
    assert (
        provider_intent("Revenue for agent@example.com", date(2026, 12, 1), "INR").kind
        == "report"
    )
    assert len(seen) == 2
