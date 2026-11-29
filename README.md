# AutoGen AI Literature Review Assistant

A multi-agent literature-review assistant: give it a topic, it searches
arXiv and produces a **citation-verified** Markdown literature review — built on the AutoGen
AgentChat stack, running on **free-tier LLMs (Groq primary, Gemini
automatic fallback)** instead of a paid OpenAI key.

## v3: planned, verified, self-correcting reviews

The v2 service handed the summary straight to the user. v3 adds an agentic pipeline (`POST /api/v2/literature-review`, plus `/stream` for SSE stage events) that checks the writer's work before returning it:

```text
planner agent ──► 2–4 complementary sub-queries (JSON plan, falls back to the topic on bad output)
      │
arXiv tool ─────► retries with exponential backoff · SQLite result cache (persistent memory)
      │           de-duplication across sub-queries · tolerates partial failures
writer agent ───► Markdown review, every claim cited as [arXiv:<id>]
      │
verifier ───────► fabricated IDs · author/year mismatches · weakly grounded sentences
      │           (lexical overlap with the cited abstract) · coverage · citation precision
      └─ fails? ─► critic feedback → writer revises (bounded, max 2 rounds) → re-verify
final ──────────► review + bibliography built from retrieved metadata (it cannot be hallucinated)
                  + verification report + per-stage timings; status ok | unverified | no_papers
```

| Module | Responsibility |
| --- | --- |
| `app/pipeline.py` | Plan → search → write → verify → revise orchestration, stage events |
| `app/planner.py` | Planner prompt and robust parsing of its JSON plan |
| `app/citations.py` | Deterministic citation and grounding verifier, critic feedback, reference builder |
| `app/tools/arxiv_tool.py` | Retries, `ToolError`, SQLite `PaperCache`, `search_many` de-duplication |

### Evaluation

`python backend/scripts/evaluate.py --offline` runs the verifier against 200 labelled drafts. Each draft is a grounded review with one of three faults injected, or a clean paraphrase:

| Metric | Result |
| --- | --- |
| Fault detection precision | 1.00 |
| Fault detection recall | 0.96 |
| False alarms on clean drafts | 0.00 |
| Fabricated arXiv IDs caught | 100% |
| Wrong author/year references caught | 100% |
| Ungrounded claims caught | 88% (lexical-overlap limit; an NLI or LLM-judge check is the next step) |

`python backend/scripts/evaluate.py --live` runs the full pipeline over 10 topics (`backend/eval/topics.txt`) with your Groq or Gemini key. It reports the pass rate, citation precision, the number of reviews containing fabricated citations before and after the revision loop, coverage and latency.

### Tests

38 tests in total. The 18 new ones use AutoGen's `ReplayChatCompletionClient` and a fake arXiv fetcher, so CI needs no keys and no network. They cover:

- de-duplication
- a hallucinated citation triggering a revision
- the revision budget being enforced
- fallback when the planner returns bad output
- every search failing
- retry, then success
- partial search failure
- cache hits
- stage streaming
- the verifier rules

## What changed from the original prototype (v2)

- ❌ Hardcoded OpenAI client → ✅ Groq + Gemini (both free, OpenAI-API-
  compatible), with automatic failover if the primary provider errors or
  rate-limits
- ❌ Backend logic imported in-process by Streamlit → ✅ standalone FastAPI
  service (`backend/`) exposing an SSE streaming endpoint; Streamlit
  (`frontend/`) is now a thin client that talks to it over HTTP
- ❌ No tests → ✅ 20 automated tests (38 as of v3) (guardrails, arXiv tool, API) — see
  `docs/TEST_PLAN.md`
- ❌ No input/output safety checks → ✅ topic validation + a prompt-
  injection filter applied to text pulled from arXiv (untrusted external
  content) — see `docs/ARCHITECTURE.md`
- ❌ No containerization/CI → ✅ Dockerfiles, `docker-compose.yml`, GitHub
  Actions CI running the test suite on every push/PR

## Quick start

```bash
cp backend/.env.example backend/.env
# add your free GROQ_API_KEY and/or GEMINI_API_KEY — see docs/RUNBOOK.md
docker compose up --build
```
Then open http://localhost:8501.

Full setup (with/without Docker), how to get free API keys, deployment
options, and troubleshooting: **[docs/RUNBOOK.md](docs/RUNBOOK.md)**

## Project structure

```
backend/
  app/
    main.py           # FastAPI app + SSE endpoint
    agents.py          # v1/v2 AutoGen team (search_agent + summarizer)
    pipeline.py        # v3 plan → search → write → verify → revise
    planner.py         # query planning
    citations.py       # citation + grounding verifier
    llm_clients.py      # Groq/Gemini client factory + automatic fallback
    guardrails.py       # input validation + injection filtering
    tools/arxiv_tool.py # arXiv search, independently testable
    config.py           # env-driven settings
  tests/                 # pytest suite (38 tests)
  Dockerfile
  requirements.txt
frontend/
  streamlit_app.py       # thin UI, calls backend over HTTP/SSE
  Dockerfile
docs/
  ARCHITECTURE.md         # design decisions, module responsibilities, known gaps
  RUNBOOK.md              # setup, deployment, troubleshooting
  TEST_PLAN.md            # automated + manual test plan
docker-compose.yml
.github/workflows/ci.yml
```

## Documentation

- **Architecture & design decisions:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Setup, deployment, troubleshooting:** [docs/RUNBOOK.md](docs/RUNBOOK.md)
- **Test plan:** [docs/TEST_PLAN.md](docs/TEST_PLAN.md)

## License

See `LICENSE` (carried over from the original project).
