from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .agents import run_litrev
from .config import settings
from .guardrails import GuardrailViolation
from .schemas import HealthResponse, LitReviewRequest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("litrev.api")

app = FastAPI(
    title="AutoGen Literature Review API",
    version="2.0.0",
    description="Multi-agent literature review service (arXiv search + summarization).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        groq_configured=bool(settings.groq_api_key),
        gemini_configured=bool(settings.gemini_api_key),
    )


@app.post("/api/v1/literature-review")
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
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unhandled error during literature review run")
            yield f"event: error\ndata: Internal error: {exc}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.exception_handler(GuardrailViolation)
async def guardrail_exception_handler(request, exc: GuardrailViolation):
    raise HTTPException(status_code=400, detail=str(exc))
