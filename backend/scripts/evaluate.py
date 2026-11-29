"""
Evaluation for the literature-review pipeline.

--offline : benchmark the citation verifier on a labelled set of drafts built by
            perturbing grounded reviews (fabricated IDs, wrong author/year,
            ungrounded claims) plus clean paraphrases. No network needed.
--live    : run the real pipeline (Groq/Gemini + arXiv) over eval/topics.txt and
            report citation precision, fabricated-citation rate before and after
            the revision loop, coverage, revisions and latency.

    python scripts/evaluate.py --offline
    python scripts/evaluate.py --live --topics eval/topics.txt
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.citations import verify  # noqa: E402

PAPERS = [
    {"arxiv_id": "2005.11401", "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
     "authors": ["Patrick Lewis"], "published": "2020-05-22",
     "summary": "Combines a parametric seq2seq generator with a dense passage retriever over Wikipedia; sets state of the art on open-domain question answering."},
    {"arxiv_id": "2310.11511", "title": "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
     "authors": ["Akari Asai"], "published": "2023-10-17",
     "summary": "Trains a language model to adaptively retrieve passages and critique its own generations with reflection tokens, improving factuality and citation accuracy."},
    {"arxiv_id": "2309.15217", "title": "RAGAS: Automated Evaluation of Retrieval Augmented Generation",
     "authors": ["Shahul Es"], "published": "2023-09-26",
     "summary": "Reference-free evaluation of retrieval augmented generation pipelines measuring faithfulness, answer relevance and context relevance."},
    {"arxiv_id": "2201.11903", "title": "Chain-of-Thought Prompting Elicits Reasoning in Large Language Models",
     "authors": ["Jason Wei"], "published": "2022-01-28",
     "summary": "Generating a chain of intermediate reasoning steps significantly improves large language models on arithmetic, commonsense and symbolic reasoning benchmarks."},
    {"arxiv_id": "2106.09685", "title": "LoRA: Low-Rank Adaptation of Large Language Models",
     "authors": ["Edward Hu"], "published": "2021-06-17",
     "summary": "Freezes pretrained weights and injects trainable low-rank decomposition matrices into transformer layers, reducing trainable parameters by 10,000 times."},
]

GROUNDED = {
    "2005.11401": [
        "RAG pairs a seq2seq generator with a dense passage retriever over Wikipedia",
        "Combining parametric generation with dense passage retrieval set state of the art on open-domain question answering",
    ],
    "2310.11511": [
        "Self-RAG lets the model adaptively retrieve passages and critique its own generations",
        "Reflection tokens improve factuality and citation accuracy",
    ],
    "2309.15217": [
        "RAGAS offers reference-free evaluation of faithfulness and context relevance",
        "Answer relevance and faithfulness of retrieval augmented generation can be scored without references",
    ],
    "2201.11903": [
        "Chain-of-thought prompting with intermediate reasoning steps improves arithmetic and commonsense reasoning",
        "Eliciting reasoning steps helps large language models on symbolic reasoning benchmarks",
    ],
    "2106.09685": [
        "LoRA freezes pretrained weights and trains low-rank decomposition matrices",
        "Low-rank adaptation cuts trainable parameters by orders of magnitude in transformer layers",
    ],
}
UNGROUNDED = [
    "Quantum annealing solves protein folding in polynomial time",
    "Graph neural networks double accuracy on molecule toxicity prediction",
    "Diffusion models generate photorealistic video at 120 frames per second",
    "Federated learning eliminates all privacy risks in hospitals",
]


def make_cases(n: int, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    kinds = ["clean", "fabricated_id", "wrong_author_year", "ungrounded_claim"]
    cases = []
    for i in range(n):
        kind = kinds[i % len(kinds)]
        ids = rng.sample(list(GROUNDED), 3)
        sents = [f"{rng.choice(GROUNDED[j])} [arXiv:{j}]." for j in ids]
        if kind == "fabricated_id":
            sents.insert(rng.randrange(len(sents) + 1),
                         f"{rng.choice(GROUNDED[ids[0]])} [arXiv:{rng.randint(2400, 2412)}.{rng.randint(10000, 99999)}].")
        elif kind == "wrong_author_year":
            sents.append(f"Prior work (Smith et al., {rng.randint(2010, 2019)}) studied this.")
        elif kind == "ungrounded_claim":
            sents.append(f"{rng.choice(UNGROUNDED)} [arXiv:{rng.choice(ids)}].")
        cases.append({"kind": kind, "text": " ".join(sents), "should_fail": kind != "clean"})
    return cases


def offline(n: int) -> dict:
    cases = make_cases(n)
    tp = fp = fn = tn = 0
    per_kind: dict[str, list[int]] = {}
    for c in cases:
        flagged = not verify(c["text"], PAPERS).passed
        per_kind.setdefault(c["kind"], []).append(int(flagged == c["should_fail"]))
        if c["should_fail"]:
            tp += flagged
            fn += not flagged
        else:
            fp += flagged
            tn += not flagged
    return {
        "cases": len(cases),
        "detection_precision": round(tp / max(tp + fp, 1), 3),
        "detection_recall": round(tp / max(tp + fn, 1), 3),
        "clean_false_alarm_rate": round(fp / max(fp + tn, 1), 3),
        "accuracy_by_kind": {k: round(sum(v) / len(v), 3) for k, v in per_kind.items()},
    }


async def live(topics: list[str], num_papers: int) -> dict:
    from app.pipeline import stream_pipeline

    rows = []
    for t in topics:
        start = time.perf_counter()
        first_report = final = None
        async for ev in stream_pipeline(t, num_papers):
            if ev["stage"] == "verify" and ev["round"] == 0:
                first_report = ev["report"]
            if ev["stage"] == "final":
                final = ev["result"]
        rows.append({
            "topic": t,
            "status": final["status"],
            "papers": len(final["papers"]),
            "revisions": final["revisions"],
            "fabricated_before": len(first_report["fabricated_ids"]) if first_report else None,
            "fabricated_after": len(final["verification"]["fabricated_ids"]),
            "citation_precision": final["verification"]["citation_precision"],
            "coverage": final["verification"]["coverage"],
            "latency_s": round(time.perf_counter() - start, 1),
        })
        print(rows[-1])
    n = len(rows)
    return {
        "topics": n,
        "pass_rate": round(sum(r["status"] == "ok" for r in rows) / n, 3),
        "mean_citation_precision": round(sum(r["citation_precision"] for r in rows) / n, 3),
        "mean_coverage": round(sum(r["coverage"] for r in rows) / n, 3),
        "reviews_with_fabrication_before_revision": sum(bool(r["fabricated_before"]) for r in rows),
        "reviews_with_fabrication_after_revision": sum(bool(r["fabricated_after"]) for r in rows),
        "mean_revisions": round(sum(r["revisions"] for r in rows) / n, 2),
        "mean_latency_s": round(sum(r["latency_s"] for r in rows) / n, 1),
        "rows": rows,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--cases", type=int, default=200)
    ap.add_argument("--topics", default="eval/topics.txt")
    ap.add_argument("--num-papers", type=int, default=6)
    ap.add_argument("--out", default="eval/results.json")
    a = ap.parse_args()
    out: dict = {}
    if a.offline or not a.live:
        out["offline_verifier"] = offline(a.cases)
    if a.live:
        topics = [l.strip() for l in Path(a.topics).read_text().splitlines() if l.strip()]
        out["live_pipeline"] = asyncio.run(live(topics, a.num_papers))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in out.items()}, indent=2))
