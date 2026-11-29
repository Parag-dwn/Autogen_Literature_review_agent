# Architecture

## Overview

```
┌────────────┐     HTTP/SSE     ┌──────────────┐     tool call     ┌────────────┐
│  Streamlit │ ───────────────▶ │   FastAPI    │ ────────────────▶ │  arXiv API │
│  Frontend  │ ◀─────────────── │   Backend    │                    └────────────┘
└────────────┘   streamed text  │ (AutoGen     │
                                 │  AgentChat   │     chat calls    ┌────────────┐
                                 │  team)       │ ─────────────────▶│ Groq (LLM) │
                                 └──────┬───────┘                   └────────────┘
                                        │ on failure, retries              │
                                        └──────────────────────────▶┌────────────┐
                                                                     │ Gemini(LLM)│
                                                                     └────────────┘
```

## Why this shape

The original prototype ran the AutoGen team **inside the Streamlit process**
and called OpenAI directly. That's fine for a personal script, but it means:
the UI and the AI logic can't scale or deploy independently, there's no way
for another client (CLI, mobile, another team's app) to reuse the review
logic, and switching LLM providers means editing the same file that also
handles UI state.

This version splits that into two independently-deployable services talking
over HTTP:

- **`backend/`** — a FastAPI service. Owns the AutoGen team, the arXiv tool,
  guardrails, and LLM provider selection. Exposes `POST /api/v1/literature-review`
  (Server-Sent Events stream) and `GET /health`.
- **`frontend/`** — a thin Streamlit app. Only responsibility is rendering
  the SSE stream. Talks to the backend via `BACKEND_URL`, never imports
  backend code.

## Backend module responsibilities

| Module | Responsibility |
|---|---|
| `config.py` | Single source of truth for env-driven settings (`pydantic-settings`). |
| `llm_clients.py` | Builds the `ChatCompletionClient` the agents use. Groq is primary; if a call to Groq raises (rate limit, timeout, 5xx), `FallbackChatCompletionClient` transparently retries the same call on Gemini. This is the **only** file that knows about specific LLM providers — adding a third free provider means changing only this file. |
| `tools/arxiv_tool.py` | Pure function wrapping the `arxiv` package. No AutoGen/LLM imports, so it's trivially unit-testable. |
| `guardrails.py` | Input validation (topic length/emptiness) and a lightweight prompt-injection filter applied to text pulled from arXiv abstracts *before* it reaches the summarizer's prompt — since that text is external/untrusted content, not something the user typed. |
| `agents.py` | Builds the two-agent `RoundRobinGroupChat` team (`search_agent`, `summarizer`) and exposes `run_litrev()`, an async generator — preserved from the original project's public interface for backwards compatibility. |
| `main.py` | FastAPI app: routes, CORS, SSE streaming, error handling. |

## Guardrails — what's covered and what isn't

**Covered in this prototype:**
- Topic length limits and empty/None rejection
- Basic prompt-injection phrase detection on both user input and on text
  fetched from arXiv (an untrusted external source) before it's concatenated
  into the summarizer's context
- `num_papers` bounds enforced both at the API schema level (Pydantic) and
  again inside the tool (defense in depth)
- Per-run timeouts via `REQUEST_TIMEOUT_SECONDS` (wire this into the FastAPI
  route with `asyncio.wait_for` before production use — see Known Gaps)

**Known gaps to close before real production traffic (see runbook "Hardening
before real production" section):**
- No authentication/API-key on the backend itself — anyone who can reach the
  URL can trigger LLM calls on your key
- No per-user rate limiting (only the *provider's* rate limit currently
  protects you)
- The injection filter is regex-based and easily evaded by a sufficiently
  motivated adversary; treat it as a speed bump, not a security boundary
- No persistence — reviews aren't stored, so there's no history/replay

## Framework choice: staying on AutoGen (AgentChat) for now

Microsoft's AutoGen classic framework is in **maintenance mode**; Microsoft
Agent Framework (MAF) is the official successor and where new investment is
going. We deliberately did **not** migrate to MAF in this pass because:

1. The two-agent, tool-calling, round-robin pattern this project needs is
   simple and AutoGen still receives security/bug fixes for it.
2. `agents.py` and `llm_clients.py` are isolated from the rest of the app
   specifically so a future MAF migration only touches those two files —
   FastAPI routes, guardrails, tests, and the frontend are all framework-
   agnostic.
3. Rewriting on a framework still stabilizing its own APIs adds migration
   risk to a first production rollout.

Revisit this once MAF's tool-calling and streaming APIs are exercised more
in the field, or once AutoGen stops receiving security patches.

## v3 additions: verification loop

- **Why a deterministic verifier and not an LLM critic?** It is cheap, reproducible and cannot itself hallucinate. The LLM writer gets concrete, checkable feedback (for example "remove [arXiv:2404.99999]"), and the revision loop has a hard upper bound (`MAX_REVISIONS`, default 2).
- **The bibliography is never model output.** It is rendered from retrieved arXiv metadata, and only for IDs that passed verification.
- **Tool failure handling.** The arXiv tool retries with exponential backoff and raises `ToolError` once retries are exhausted. `search_many` drops the failed sub-queries and carries on, and the pipeline returns `no_papers` instead of crashing.
- **Memory.** `PaperCache` (SQLite, 7-day TTL, normalised query keys) persists search results across runs and processes. This matters because arXiv rate-limits aggressively.
- **Known gap.** Grounding uses lexical overlap, which catches 88% of injected ungrounded claims offline. The planned upgrade is an NLI or LLM-as-judge faithfulness check, with RAGAS-style scoring on the live eval.
