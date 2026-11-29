import pytest


@pytest.fixture(autouse=True)
def _no_persistent_cache(monkeypatch):
    """Keep tests hermetic: no on-disk arXiv cache unless a test opts in."""
    from app.config import settings

    monkeypatch.setattr(settings, "cache_path", "")
    monkeypatch.setattr(settings, "tool_backoff_seconds", 0.0)
