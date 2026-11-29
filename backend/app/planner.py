"""Query planning: turn a topic into a few complementary arXiv sub-queries."""
from __future__ import annotations

import json
import re

PLANNER_SYSTEM = (
    "You plan literature searches. Given a research topic, return 2-4 short, "
    "complementary arXiv search queries that together cover the topic "
    "(e.g. core method, evaluation/benchmarks, applications, limitations). "
    'Reply with JSON only: {"sub_queries": ["...", "..."]}'
)


def parse_plan(text: str, topic: str, max_queries: int) -> list[str]:
    """Parse the planner's JSON; fall back to the raw topic on bad output."""
    match = re.search(r"\{.*\}", text or "", re.S)
    queries: list[str] = []
    if match:
        try:
            raw = json.loads(match.group(0)).get("sub_queries", [])
            queries = [q.strip() for q in raw if isinstance(q, str) and 2 < len(q.strip()) <= 200]
        except (json.JSONDecodeError, AttributeError):
            queries = []
    seen: set[str] = set()
    unique = []
    for q in [topic, *queries]:
        k = q.lower()
        if k not in seen:
            seen.add(k)
            unique.append(q)
    return unique[: max(1, max_queries)]
