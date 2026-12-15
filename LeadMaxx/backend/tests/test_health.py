from unittest.mock import MagicMock

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_liveness_does_not_contact_database(monkeypatch):
    connect = MagicMock(side_effect=AssertionError("Unexpected database connection"))
    monkeypatch.setattr(psycopg, "connect", connect)

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["cache-control"] == "no-store"
    connect.assert_not_called()


def test_readiness_executes_query(monkeypatch):
    connect = MagicMock()
    monkeypatch.setattr(psycopg, "connect", connect)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["cache-control"] == "no-store"
    connect.return_value.__enter__.return_value.execute.assert_called_once_with(
        "SELECT 1"
    )
    connect.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize("failure_stage", ["connect", "query"])
def test_readiness_sanitizes_database_errors(monkeypatch, caplog, failure_stage):
    error = psycopg.OperationalError("internal-db.example private-password")
    connect = MagicMock()
    if failure_stage == "connect":
        connect.side_effect = error
    else:
        connect.return_value.__enter__.return_value.execute.side_effect = error
    monkeypatch.setattr(psycopg, "connect", connect)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert response.headers["cache-control"] == "no-store"
    assert caplog.text == ""


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_only_health_routes_are_public(path):
    assert client.get(path).status_code == 404
