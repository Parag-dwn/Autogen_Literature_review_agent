import json

import pytest
from autogen_ext.models.replay import ReplayChatCompletionClient

from app.pipeline import run_pipeline, stream_pipeline
from app.planner import parse_plan
from app.tools.arxiv_tool import PaperCache, ToolError, search_arxiv, search_many
from tests.fixtures import GOOD_REVIEW, HALLUCINATED_REVIEW, fake_fetch

TWO_PAPER_REVIEW = GOOD_REVIEW.rsplit(" RAGAS", 1)[0]
PLAN = json.dumps({"sub_queries": ["RAG evaluation benchmarks"]})


def client(*responses):
    return ReplayChatCompletionClient(list(responses))


@pytest.mark.asyncio
async def test_happy_path_plans_dedups_and_verifies():
    r = await run_pipeline("Retrieval Augmented Generation", 3,
                           model_client=client(PLAN, GOOD_REVIEW), fetch=fake_fetch)
    assert r.status == "ok" and r.revisions == 0
    assert r.sub_queries == ["Retrieval Augmented Generation", "RAG evaluation benchmarks"]
    ids = [p["arxiv_id"].split("v")[0] for p in r.papers]
    assert len(ids) == len(set(ids)) == 3  # Self-RAG found twice, kept once
    assert "## References" in r.review and r.verification["citation_precision"] == 1.0


@pytest.mark.asyncio
async def test_hallucinated_citation_triggers_revision():
    r = await run_pipeline("Retrieval Augmented Generation", 3,
                           model_client=client(PLAN, HALLUCINATED_REVIEW, GOOD_REVIEW), fetch=fake_fetch)
    assert r.revisions == 1 and r.status == "ok"
    assert "2404.99999" not in r.review


@pytest.mark.asyncio
async def test_revision_budget_is_bounded():
    r = await run_pipeline("Retrieval Augmented Generation", 3,
                           model_client=client(PLAN, *[HALLUCINATED_REVIEW] * 5), fetch=fake_fetch)
    assert r.revisions == 2 and r.status == "unverified"
    assert "[arXiv:2404.99999] " not in r.review.split("## References")[1]


@pytest.mark.asyncio
async def test_bad_planner_output_falls_back_to_topic():
    r = await run_pipeline("Retrieval Augmented Generation", 2,
                           model_client=client("sure! here are queries", TWO_PAPER_REVIEW), fetch=fake_fetch)
    assert r.sub_queries == ["Retrieval Augmented Generation"]
    assert r.status == "ok"


@pytest.mark.asyncio
async def test_all_searches_fail_gracefully():
    def broken(q, n):
        raise ConnectionError("arXiv down")

    r = await run_pipeline("Retrieval Augmented Generation", 2,
                           model_client=client(PLAN), fetch=broken)
    assert r.status == "no_papers" and len(r.failed_queries) == 2


@pytest.mark.asyncio
async def test_stream_emits_stages():
    stages = [e["stage"] async for e in stream_pipeline(
        "Retrieval Augmented Generation", 3, model_client=client(PLAN, GOOD_REVIEW), fetch=fake_fetch)]
    assert stages == ["plan", "search", "verify", "final"]


def test_search_retries_then_succeeds():
    calls = {"n": 0}

    def flaky(q, n):
        calls["n"] += 1
        if calls["n"] < 3:
            raise TimeoutError("slow")
        return fake_fetch(q, n)

    assert search_arxiv("retrieval augmented generation", 2, fetch=flaky, retries=2)
    assert calls["n"] == 3


def test_search_raises_tool_error_after_retries():
    with pytest.raises(ToolError):
        search_arxiv("x", 2, fetch=lambda q, n: (_ for _ in ()).throw(OSError("down")), retries=1)


def test_partial_failure_keeps_other_queries():
    def mixed(q, n):
        if "benchmarks" in q:
            raise OSError("down")
        return fake_fetch(q, n)

    papers, failed = search_many(["retrieval augmented generation", "RAG evaluation benchmarks"], 3, 5, fetch=mixed)
    assert len(papers) == 2 and failed == ["RAG evaluation benchmarks"]


def test_persistent_cache_avoids_refetch(tmp_path, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "cache_path", str(tmp_path / "c.sqlite"))
    calls = {"n": 0}

    def counting(q, n):
        calls["n"] += 1
        return fake_fetch(q, n)

    search_arxiv("retrieval augmented generation", 2, fetch=counting)
    search_arxiv("Retrieval  Augmented Generation", 2, fetch=counting)  # normalised key
    assert calls["n"] == 1
    assert PaperCache(tmp_path / "c.sqlite").get("retrieval augmented generation", 2)


def test_parse_plan_dedups_and_caps():
    long_q = "x" * 300
    q = parse_plan(json.dumps({"sub_queries": ["RAG", "rag", "a", "eval of rag", long_q]}), "RAG", 3)
    assert q == ["RAG", "eval of rag"]
