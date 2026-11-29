"""Regression tests for the security audit findings."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    from app.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "groq_api_key", "dummy")
    return TestClient(app, raise_server_exceptions=False)


async def _ok_stream(*a, **k):
    yield {"stage": "plan", "sub_queries": ["x"]}


@pytest.mark.parametrize("path", ["/api/v1/literature-review", "/api/v2/literature-review",
                                  "/api/v2/literature-review/stream"])
def test_api_key_enforced_when_configured(client, monkeypatch, path):
    from app.config import settings

    monkeypatch.setattr(settings, "api_key", "s3cret-key")
    body = {"topic": "rag", "num_papers": 2}
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers={"X-API-Key": "wrong"}).status_code == 401


def test_valid_api_key_accepted(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "api_key", "s3cret-key")
    with patch("app.main.stream_pipeline", _ok_stream):
        r = client.post("/api/v2/literature-review/stream", json={"topic": "rag", "num_papers": 2},
                        headers={"X-API-Key": "s3cret-key"})
    assert r.status_code == 200 and "event: plan" in r.text


def test_internal_errors_not_leaked(client):
    async def boom(*a, **k):
        raise RuntimeError("key=gsk_live_ABC123 upstream failure")
        yield

    with patch("app.main.stream_pipeline", boom):
        r = client.post("/api/v2/literature-review/stream", json={"topic": "rag", "num_papers": 2})
    assert "gsk_live_ABC123" not in r.text and "ref " in r.text

    async def boom_run(*a, **k):
        raise RuntimeError("key=gsk_live_ABC123")

    with patch("app.main.run_pipeline", boom_run):
        r = client.post("/api/v2/literature-review", json={"topic": "rag", "num_papers": 2})
    assert r.status_code == 500 and "gsk_live_ABC123" not in r.text
