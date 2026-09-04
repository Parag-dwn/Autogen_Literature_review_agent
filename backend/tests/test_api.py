from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _set_dummy_key(monkeypatch):
    # NOTE: `settings` is a module-level singleton read once at import time,
    # so monkeypatching the env var alone won't affect an already-imported
    # process. We patch the singleton's attribute directly instead, which
    # is also the recommended way to override config in tests generally.
    from app.config import settings

    monkeypatch.setattr(settings, "groq_api_key", "dummy-key-for-tests")


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["groq_configured"] is True


def test_literature_review_rejects_empty_topic(client):
    resp = client.post("/api/v1/literature-review", json={"topic": "", "num_papers": 3})
    # Empty topic fails pydantic validation is NOT the case here since topic
    # is just a str; the guardrail fires inside the stream, surfaced as an
    # SSE error event with a 200 status (streaming has already started).
    assert resp.status_code == 200
    assert "error" in resp.text.lower()


async def _fake_run_litrev(topic: str, num_papers: int = 5):
    yield "---------- search_agent ----------\nFound 1 paper.\n"
    yield "---------- summarizer ----------\n## Review\nSome content. REVIEW_COMPLETE\n"


def test_literature_review_streams_chunks(client):
    with patch("app.main.run_litrev", _fake_run_litrev):
        resp = client.post(
            "/api/v1/literature-review",
            json={"topic": "transformers", "num_papers": 2},
        )
        assert resp.status_code == 200
        assert "search_agent" in resp.text
        assert "summarizer" in resp.text
        assert "event: done" in resp.text


def test_literature_review_rejects_bad_num_papers(client):
    resp = client.post(
        "/api/v1/literature-review",
        json={"topic": "transformers", "num_papers": 0},
    )
    # caught by pydantic's ge=1 constraint -> 422
    assert resp.status_code == 422
