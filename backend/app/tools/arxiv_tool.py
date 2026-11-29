"""
arXiv search tool with retries, a persistent result cache and multi-query
de-duplication. Kept as plain functions so it is unit-testable without any
agent or LLM, and wrapped as an AutoGen FunctionTool by the agent layer.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import arxiv

from ..config import settings

logger = logging.getLogger("litrev.arxiv")


@dataclass
class Paper:
    title: str
    authors: list[str]
    published: str
    summary: str
    pdf_url: str
    arxiv_id: str


class ToolError(RuntimeError):
    """Raised when the search tool fails after all retries."""


class PaperCache:
    """SQLite-backed cache of query -> results. Acts as the agent's
    persistent memory: repeated or overlapping reviews reuse earlier
    searches instead of re-hitting arXiv (which rate-limits aggressively)."""

    def __init__(self, path: str | Path, ttl_seconds: int = 7 * 24 * 3600) -> None:
        self.path = str(path)
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS searches (key TEXT PRIMARY KEY, ts REAL, payload TEXT)"
            )

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    @staticmethod
    def key(query: str, num_papers: int) -> str:
        return f"{' '.join(query.lower().split())}|{num_papers}"

    def get(self, query: str, num_papers: int) -> list[dict] | None:
        with self._lock, self._conn() as c:
            row = c.execute(
                "SELECT ts, payload FROM searches WHERE key = ?", (self.key(query, num_papers),)
            ).fetchone()
        if row and time.time() - row[0] < self.ttl:
            return json.loads(row[1])
        return None

    def put(self, query: str, num_papers: int, papers: list[dict]) -> None:
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO searches VALUES (?, ?, ?)",
                (self.key(query, num_papers), time.time(), json.dumps(papers)),
            )


_cache: PaperCache | None = None


def get_cache() -> PaperCache | None:
    global _cache
    if not settings.cache_path:
        return None
    if _cache is None or _cache.path != settings.cache_path:
        _cache = PaperCache(settings.cache_path)
    return _cache


def _fetch_from_arxiv(query: str, num_papers: int) -> list[dict]:
    search = arxiv.Search(query=query, max_results=num_papers, sort_by=arxiv.SortCriterion.Relevance)
    client = arxiv.Client(page_size=num_papers, delay_seconds=3.0, num_retries=1)
    results: list[dict] = []
    for result in client.results(search):
        paper = Paper(
            title=result.title.strip(),
            authors=[a.name for a in result.authors],
            published=result.published.strftime("%Y-%m-%d") if result.published else "unknown",
            summary=result.summary.strip().replace("\n", " "),
            pdf_url=result.pdf_url,
            arxiv_id=result.get_short_id(),
        )
        results.append(asdict(paper))
    return results


def search_arxiv(
    query: str,
    num_papers: int = 5,
    *,
    fetch: Callable[[str, int], list[dict]] | None = None,
    retries: int | None = None,
    backoff_seconds: float | None = None,
) -> list[dict]:
    """Search arXiv and return up to `num_papers` results as plain dicts.

    Uses the persistent cache first, then retries the network call with
    exponential backoff. Raises ValueError on invalid input and ToolError
    when every attempt fails, so the agent layer can degrade gracefully.
    """
    if not query or not query.strip():
        raise ValueError("query must be a non-empty string")
    num_papers = max(1, min(int(num_papers), settings.max_papers))

    cache = get_cache()
    if cache is not None:
        hit = cache.get(query, num_papers)
        if hit is not None:
            logger.info("arXiv cache hit for %r", query)
            return hit

    fetch = fetch or _fetch_from_arxiv
    retries = settings.tool_retries if retries is None else retries
    backoff = settings.tool_backoff_seconds if backoff_seconds is None else backoff_seconds
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            papers = fetch(query, num_papers)
            if cache is not None:
                cache.put(query, num_papers, papers)
            return papers
        except Exception as exc:  # noqa: BLE001 - network/HTTP/parsing failures
            last = exc
            logger.warning("arXiv search failed (attempt %d/%d): %s", attempt + 1, retries + 1, exc)
            if attempt < retries:
                time.sleep(backoff * (2**attempt))
    raise ToolError(f"arXiv search failed after {retries + 1} attempts: {last}")


def search_many(
    queries: list[str],
    per_query: int,
    max_total: int,
    *,
    fetch: Callable[[str, int], list[dict]] | None = None,
) -> tuple[list[dict], list[str]]:
    """Run several sub-queries, de-duplicate by arXiv ID (keeping the first
    occurrence, which preserves each sub-query's relevance order), and
    return (papers, failed_queries). Partial failures are tolerated."""
    seen: set[str] = set()
    papers: list[dict] = []
    failed: list[str] = []
    for q in queries:
        try:
            results = search_arxiv(q, per_query, fetch=fetch)
        except ToolError:
            failed.append(q)
            continue
        for p in results:
            pid = p["arxiv_id"].split("v")[0]
            if pid not in seen:
                seen.add(pid)
                papers.append({**p, "found_by": q})
    return papers[:max_total], failed
