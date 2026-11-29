"""
Centralized configuration. All secrets/config come from environment
variables (or a local .env file for development) — nothing is hardcoded.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Groq (primary, free tier, OpenAI-compatible) ---
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "llama-3.3-70b-versatile"

    # --- Gemini (fallback, free tier, OpenAI-compatible endpoint) ---
    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_model: str = "gemini-2.0-flash"

    # --- App behaviour ---
    max_papers: int = 10
    request_timeout_seconds: int = 60
    max_topic_length: int = 300
    allowed_origins: str = "http://localhost:8501"  # comma separated

    # --- Access control ---
    # When set, review endpoints require header `X-API-Key: <value>`. Set this
    # for any deployment reachable by others, or anyone can spend your LLM quota.
    api_key: str | None = None

    # --- Agentic pipeline ---
    cache_path: str = "arxiv_cache.sqlite"   # empty string disables the cache
    tool_retries: int = 2
    tool_backoff_seconds: float = 1.0
    max_sub_queries: int = 4
    max_revisions: int = 2
    min_grounding_overlap: float = 0.08

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
