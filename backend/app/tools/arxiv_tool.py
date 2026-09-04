"""
arXiv search tool. Kept as a plain, independently-testable function so it
can be unit tested without spinning up any agent or LLM call, and wrapped
as an AutoGen FunctionTool for use inside the agent team.
"""
from __future__ import annotations

from dataclasses import dataclass

import arxiv

from ..config import settings


@dataclass
class Paper:
    title: str
    authors: list[str]
    published: str
    summary: str
    pdf_url: str
    arxiv_id: str


def search_arxiv(query: str, num_papers: int = 5) -> list[dict]:
    """Search arXiv for papers matching `query` and return the top
    `num_papers` results as plain dicts (JSON-serializable, so this is
    safe to use directly as a FunctionTool return value).

    Raises ValueError on invalid input so bad tool calls fail loudly
    instead of silently returning nothing.
    """
    if not query or not query.strip():
        raise ValueError("query must be a non-empty string")

    num_papers = max(1, min(int(num_papers), settings.max_papers))

    search = arxiv.Search(
        query=query,
        max_results=num_papers,
        sort_by=arxiv.SortCriterion.Relevance,
    )

    client = arxiv.Client()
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
        results.append(paper.__dict__)

    return results
