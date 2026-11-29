from app.citations import format_references, verify
from tests.fixtures import GOOD_REVIEW, HALLUCINATED_REVIEW, PAPERS

ALL = PAPERS["retrieval augmented generation"] + PAPERS["rag evaluation benchmarks"][:1]


def test_good_review_passes():
    r = verify(GOOD_REVIEW, ALL)
    assert r.passed and r.citation_precision == 1.0 and r.coverage == 1.0
    assert not r.weak_sentences


def test_fabricated_id_detected():
    r = verify(HALLUCINATED_REVIEW, ALL)
    assert not r.passed
    assert r.fabricated_ids == ["2404.99999"]
    assert "2404.99999" in r.feedback()


def test_version_suffix_normalised():
    r = verify("RAG with a dense passage retriever over Wikipedia [arXiv:2005.11401v4].", ALL)
    assert r.fabricated_ids == [] and r.cited_ids == ["2005.11401"]


def test_ungrounded_sentence_flagged():
    text = "Quantum annealing solves protein folding exactly [arXiv:2005.11401]."
    r = verify(text, ALL)
    assert r.weak_sentences and not r.passed


def test_author_year_mismatch():
    text = GOOD_REVIEW + " As shown by (Smith et al., 2019) retrieval helps."
    r = verify(text, ALL)
    assert r.author_year_mismatches == ["(Smith et al., 2019)"]
    assert verify(GOOD_REVIEW + " (Lewis et al., 2020)", ALL).author_year_mismatches == []


def test_no_citations_fails():
    assert not verify("RAG is great.", ALL).passed


def test_references_built_from_metadata_only():
    refs = format_references(["2005.11401", "2404.99999"], ALL)
    assert "Patrick Lewis" in refs and "2404.99999" not in refs
