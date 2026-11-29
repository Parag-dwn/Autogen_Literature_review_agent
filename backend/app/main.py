from __future__ import annotations

import logging
import secrets
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .agents import run_litrev
from .pipeline import event_to_sse, run_pipeline, stream_pipeline
from .config import settings
from .guardrails import GuardrailViolation
from .schemas import HealthResponse, LitReviewRequest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("litrev.api")

app = FastAPI(
    title="AutoGen Literature Review API",
    version="3.0.0",
    description="Multi-agent literature review service (arXiv search + summarization).",
)

def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Constant-time API key check; a no-op when API_KEY is not configured."""
    expected = settings.api_key
    if expected and not (x_api_key and secrets.compare_digest(x_api_key, expected)):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")


def _internal_error(context: str) -> str:
    """Log the full exception server-side; give the client only a reference ID."""
    ref = uuid.uuid4().hex[:12]
    logger.exception("Unhandled error during %s (ref=%s)", context, ref)
    return f"Internal error (ref {ref}). Check server logs."


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        groq_configured=bool(settings.groq_api_key),
        gemini_configured=bool(settings.gemini_api_key),
    )


@app.post("/api/v1/literature-review", dependencies=[Depends(require_api_key)])
async def literature_review(request: LitReviewRequest) -> StreamingResponse:
    """Streams the literature review back as Server-Sent Events so a
    frontend can render it incrementally, matching the original
    project's real-time-streaming behaviour."""

    async def event_stream():
        try:
            async for chunk in run_litrev(request.topic, request.num_papers):
                # SSE format: each event is "data: <payload>\n\n"
                safe_chunk = chunk.replace("\n", "\\n")
                yield f"data: {safe_chunk}\n\n"
            yield "event: done\ndata: {}\n\n"
        except GuardrailViolation as exc:
            yield f"event: error\ndata: {exc}\n\n"
        except Exception:  # noqa: BLE001
            yield f"event: error\ndata: {_internal_error('v1 review run')}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/api/v2/literature-review", dependencies=[Depends(require_api_key)])
async def literature_review_v2(request: LitReviewRequest) -> dict:
    """Planned, verified review: returns the review, the papers, the
    citation verification report and per-stage timings as JSON."""
    try:
        result = await run_pipeline(request.topic, request.num_papers)
    except GuardrailViolation as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=_internal_error("v2 review run")) from exc
    return result.to_dict()


@app.post("/api/v2/literature-review/stream", dependencies=[Depends(require_api_key)])
async def literature_review_v2_stream(request: LitReviewRequest) -> StreamingResponse:
    """Streams stage events (plan, search, verify rounds, final) as SSE."""

    async def events():
        try:
            async for event in stream_pipeline(request.topic, request.num_papers):
                yield event_to_sse(event)
        except GuardrailViolation as exc:
            yield f"event: error\ndata: {exc}\n\n"
        except Exception:  # noqa: BLE001
            yield f"event: error\ndata: {_internal_error('v2 review run')}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@app.exception_handler(GuardrailViolation)
async def guardrail_exception_handler(request, exc: GuardrailViolation):
    raise HTTPException(status_code=400, detail=str(exc))
