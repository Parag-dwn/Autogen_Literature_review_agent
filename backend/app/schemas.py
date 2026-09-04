from __future__ import annotations

from pydantic import BaseModel, Field


class LitReviewRequest(BaseModel):
    topic: str = Field(..., description="Research topic to review, e.g. 'Retrieval-Augmented Generation'")
    num_papers: int = Field(5, ge=1, le=20, description="Number of papers to retrieve from arXiv")


class LitReviewChunk(BaseModel):
    """One streamed event back to the client."""
    type: str  # "status" | "token" | "done" | "error"
    content: str


class HealthResponse(BaseModel):
    status: str
    groq_configured: bool
    gemini_configured: bool
