"""
Deterministic citation verification for generated literature reviews.

The writer agent must cite papers as [arXiv:<id>]. This module checks a draft
against the papers that were actually retrieved and reports:

* fabricated citations: IDs that were never retrieved (hallucinations)
* author/year mismatches in "(Surname et al., YYYY)" style references
* weakly grounded sentences: a cited sentence that shares almost no content
  words with the cited abstract
* coverage: share of retrieved papers that the review actually uses

The report drives the revise loop in pipeline.py and the evaluation metrics.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

CITE_RE = re.compile(r"\[arXiv:\s*([0-9]{4}\.[0-9]{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/[0-9]{7})(?:v\d+)?\]", re.I)
AUTHOR_YEAR_RE = re.compile(r"\(([A-Z][A-Za-z'\-]+)(?: et al\.)?,\s*(\d{4})\)")
_WORD = re.compile(r"[a-z][a-z0-9\-]{2,}")
_STOP = set(
    "the and for with that this from are was were has have been their which these those into onto "
    "using use used based such also can may our its than then them they more most other some study "
    "paper papers work works approach approaches method methods results show shows propose proposes "
    "proposed present presents new novel recent model models review literature et al".split()
)


def _norm_id(raw: str) -> str:
    return re.sub(r"v\d+$", "", raw.strip())


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


@dataclass
class VerificationReport:
    cited_ids: list[str] = field(default_factory=list)
    fabricated_ids: list[str] = field(default_factory=list)
    author_year_mismatches: list[str] = field(default_factory=list)
    weak_sentences: list[str] = field(default_factory=list)
    cited_sentences: int = 0
    coverage: float = 0.0
    citation_precision: float = 0.0
    passed: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    def feedback(self) -> str:
        """Actionable critique for the writer agent's revision round."""
        lines = []
        if self.fabricated_ids:
            lines.append(
                "Remove or replace these citations; they are NOT among the retrieved papers: "
                + ", ".join(f"[arXiv:{i}]" for i in self.fabricated_ids)
            )
        if self.author_year_mismatches:
            lines.append(
                "Fix author/year references that do not match any retrieved paper: "
                + "; ".join(self.author_year_mismatches)
            )
        if self.weak_sentences:
            lines.append(
                "These sentences are not supported by the abstract they cite; rewrite them "
                "using only facts from that abstract:\n- " + "\n- ".join(s[:200] for s in self.weak_sentences[:5])
            )
        if self.cited_sentences == 0:
            lines.append("Cite every claim with [arXiv:<id>] using the retrieved papers.")
        return "\n".join(lines)


def verify(review: str, papers: list[dict], *, min_overlap: float = 0.08, max_weak_ratio: float = 0.2) -> VerificationReport:
    by_id = {_norm_id(p["arxiv_id"]): p for p in papers}
    report = VerificationReport()

    cited = [_norm_id(m) for m in CITE_RE.findall(review)]
    report.cited_ids = sorted(set(cited))
    report.fabricated_ids = sorted({c for c in cited if c not in by_id})
    valid = [c for c in report.cited_ids if c in by_id]
    report.citation_precision = round(len(valid) / len(report.cited_ids), 4) if report.cited_ids else 0.0
    report.coverage = round(len(valid) / len(by_id), 4) if by_id else 0.0

    known = {
        (a.split()[-1].lower(), p["published"][:4])
        for p in papers
        for a in p.get("authors", [])[:3]
    }
    for surname, year in AUTHOR_YEAR_RE.findall(review):
        if (surname.lower(), year) not in known:
            report.author_year_mismatches.append(f"({surname} et al., {year})")

    for sent in _sentences(review):
        ids = [_norm_id(m) for m in CITE_RE.findall(sent)]
        ids = [i for i in ids if i in by_id]
        if not ids:
            continue
        report.cited_sentences += 1
        words = _content_words(CITE_RE.sub(" ", sent))
        if not words:
            continue
        best = max(
            len(words & _content_words(by_id[i]["title"] + " " + by_id[i]["summary"])) / len(words)
            for i in ids
        )
        if best < min_overlap:
            report.weak_sentences.append(sent)

    weak_ratio = len(report.weak_sentences) / report.cited_sentences if report.cited_sentences else 1.0
    report.passed = (
        not report.fabricated_ids
        and not report.author_year_mismatches
        and report.cited_sentences > 0
        and weak_ratio <= max_weak_ratio
    )
    return report


def format_references(review_ids: list[str], papers: list[dict]) -> str:
    """Build a verified reference list from retrieved metadata (never from
    model output), so the bibliography itself cannot be hallucinated."""
    by_id = {_norm_id(p["arxiv_id"]): p for p in papers}
    lines = ["## References"]
    for pid in review_ids:
        p = by_id.get(pid)
        if not p:
            continue
        authors = ", ".join(p["authors"][:3]) + (" et al." if len(p["authors"]) > 3 else "")
        lines.append(f"- [arXiv:{pid}] {authors} ({p['published'][:4]}). *{p['title']}*. {p['pdf_url']}")
    return "\n".join(lines)
