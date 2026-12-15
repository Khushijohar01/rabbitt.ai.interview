from datetime import date

from fastapi.testclient import TestClient

from app import guest_demo
from app.main import app

client = TestClient(app)


def test_demo_disabled_by_default(monkeypatch):
    monkeypatch.delenv("GUEST_DEMO_ENABLED", raising=False)
    assert client.get("/api/v1/demo/status").json() == {"enabled": False}
    assert client.get("/api/v1/demo/overview").status_code == 404


def test_demo_has_fixed_workspace_and_read_only_access(monkeypatch):
    monkeypatch.setenv("GUEST_DEMO_ENABLED", "true")

    def report(actor, query, now):
        assert actor.workspace_id == guest_demo.fixture_actor().workspace_id
        assert actor.permissions == frozenset({"analytics:read"})
        assert query.date_from == date(2026, 1, 1)
        assert query.date_to == date(2026, 12, 1)
        return {"sample": True}

    monkeypatch.setattr(guest_demo, "calculate_report", report)
    assert client.get("/api/v1/demo/overview").json() == {"sample": True}
    assert client.get("/api/v1/demo/overview?workspace_id=another").status_code == 422
    assert client.post("/api/v1/demo/overview").status_code in (404, 405)
    assert client.get("/api/v1/overview").status_code == 401
