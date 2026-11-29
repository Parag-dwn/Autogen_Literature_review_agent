PAPERS = {
    "retrieval augmented generation": [
        {"title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
         "authors": ["Patrick Lewis", "Ethan Perez"], "published": "2020-05-22",
         "summary": "We combine a parametric seq2seq generator with a dense passage retriever over Wikipedia; RAG models set state of the art on open-domain question answering.",
         "pdf_url": "https://arxiv.org/pdf/2005.11401", "arxiv_id": "2005.11401v4"},
        {"title": "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
         "authors": ["Akari Asai", "Zeqiu Wu"], "published": "2023-10-17",
         "summary": "Self-RAG trains a language model to adaptively retrieve passages and critique its own generations with reflection tokens, improving factuality and citation accuracy.",
         "pdf_url": "https://arxiv.org/pdf/2310.11511", "arxiv_id": "2310.11511v1"},
    ],
    "rag evaluation benchmarks": [
        {"title": "RAGAS: Automated Evaluation of Retrieval Augmented Generation",
         "authors": ["Shahul Es", "Jithin James"], "published": "2023-09-26",
         "summary": "RAGAS is a framework for reference-free evaluation of retrieval augmented generation pipelines measuring faithfulness, answer relevance and context relevance.",
         "pdf_url": "https://arxiv.org/pdf/2309.15217", "arxiv_id": "2309.15217v1"},
        # duplicate of a paper found by another sub-query
        {"title": "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
         "authors": ["Akari Asai", "Zeqiu Wu"], "published": "2023-10-17",
         "summary": "Self-RAG trains a language model to adaptively retrieve passages and critique its own generations with reflection tokens, improving factuality and citation accuracy.",
         "pdf_url": "https://arxiv.org/pdf/2310.11511", "arxiv_id": "2310.11511v2"},
    ],
}


def fake_fetch(query: str, n: int) -> list[dict]:
    return [dict(p) for p in PAPERS.get(query.lower(), [])][:n]


GOOD_REVIEW = (
    "# Retrieval-Augmented Generation\n"
    "RAG combines a seq2seq generator with a dense passage retriever over Wikipedia for open-domain "
    "question answering [arXiv:2005.11401]. Self-RAG trains a model to adaptively retrieve passages "
    "and critique its own generations with reflection tokens [arXiv:2310.11511]. RAGAS evaluates "
    "faithfulness and context relevance of retrieval augmented generation pipelines [arXiv:2309.15217]."
)
HALLUCINATED_REVIEW = GOOD_REVIEW + (
    " Graph-based retrieval doubles accuracy on multi-hop benchmarks [arXiv:2404.99999]."
)
