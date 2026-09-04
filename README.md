# AutoGen AI Literature Review Assistant

A multi-agent literature-review assistant: give it a topic, it searches
arXiv and produces a Markdown literature review — built on the AutoGen
AgentChat stack, running on **free-tier LLMs (Groq primary, Gemini
automatic fallback)** instead of a paid OpenAI key.

## What changed from the original prototype

- ❌ Hardcoded OpenAI client → ✅ Groq + Gemini (both free, OpenAI-API-
  compatible), with automatic failover if the primary provider errors or
  rate-limits
- ❌ Backend logic imported in-process by Streamlit → ✅ standalone FastAPI
  service (`backend/`) exposing an SSE streaming endpoint; Streamlit
  (`frontend/`) is now a thin client that talks to it over HTTP
- ❌ No tests → ✅ 20 automated tests (guardrails, arXiv tool, API) — see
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
    agents.py          # AutoGen team (search_agent + summarizer)
    llm_clients.py      # Groq/Gemini client factory + automatic fallback
    guardrails.py       # input validation + injection filtering
    tools/arxiv_tool.py # arXiv search, independently testable
    config.py           # env-driven settings
  tests/                 # pytest suite (20 tests)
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
