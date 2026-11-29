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

43 tests in total (including 5 security regression tests). The 18 new ones use AutoGen's `ReplayChatCompletionClient` and a fake arXiv fetcher, so CI needs no keys and no network. They cover:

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

## Security

A security audit was carried out on 2026-11-29 using Bandit, pip-audit, detect-secrets and a manual review. Regression tests are in `backend/tests/test_security.py`.

| Finding | Fix |
| --- | --- |
| Review endpoints had no authentication, so anyone who could reach the API could spend your Groq/Gemini quota. | An optional `X-API-Key` check (constant-time comparison). Docker Compose now requires `API_KEY`, and the frontend sends it. |
| Error events returned the raw exception text to the client, which could expose upstream URLs or key fragments. | Clients now get a reference ID only. Full details go to the server log. |
| The frontend pinned `streamlit` 1.63, which pulls in `pillow` 12.3.0 (42 known CVEs), and `requests` 2.32.3 (4 CVEs). | `streamlit` 1.67.0, `pillow` 13.0.0 and `requests` 2.34.2. pip-audit is now clean. |
| The frontend container ran as root. | It now runs as a non-root `appuser`. |
| CORS allowed every method and header, and the backend was published on all interfaces. | CORS is limited to GET/POST with `Content-Type` and `X-API-Key`. The backend is bound to `127.0.0.1`. |
| CI ran with GitHub's default token permissions. | CI now runs with `permissions: contents: read`. |

There is still no rate limiting; deploy behind a gateway for public use. Injected instructions in paper abstracts are stripped by pattern matching (defence in depth), and the citation verifier independently rejects any citation the writer invents.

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
export API_KEY=$(openssl rand -hex 24)   # required: protects the API (and your LLM quota)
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
