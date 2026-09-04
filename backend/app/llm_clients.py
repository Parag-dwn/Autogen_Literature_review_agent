"""
Model-client layer.

Design goal: the rest of the app (agents.py) only ever imports
`get_model_client()` from this file and talks to the generic AutoGen
`ChatCompletionClient` interface. Swapping providers, adding a new
free-tier provider, or migrating away from AutoGen's OpenAI-compatible
client later only touches this file.

Groq and Gemini both expose OpenAI-compatible chat-completions endpoints,
so both are wrapped with `OpenAIChatCompletionClient` and just differ by
base_url / api_key / model name. `FallbackChatCompletionClient` tries the
primary client first and transparently retries on the secondary if the
primary raises (e.g. free-tier rate limit, transient 5xx, timeout).
"""
from __future__ import annotations

import logging
from typing import Any, AsyncGenerator, Sequence

from autogen_core.models import (
    ChatCompletionClient,
    CreateResult,
    LLMMessage,
)
from autogen_core.tools import Tool, ToolSchema
from autogen_ext.models.openai import OpenAIChatCompletionClient

from .config import settings

logger = logging.getLogger("litrev.llm_clients")


def _groq_client() -> OpenAIChatCompletionClient | None:
    if not settings.groq_api_key:
        return None
    return OpenAIChatCompletionClient(
        model=settings.groq_model,
        api_key=settings.groq_api_key,
        base_url=settings.groq_base_url,
        # Groq models aren't in AutoGen's known-model registry, so we must
        # declare capabilities explicitly.
        model_info={
            "vision": False,
            "function_calling": True,
            "json_output": True,
            "family": "unknown",
            "structured_output": False,
        },
    )


def _gemini_client() -> OpenAIChatCompletionClient | None:
    if not settings.gemini_api_key:
        return None
    return OpenAIChatCompletionClient(
        model=settings.gemini_model,
        api_key=settings.gemini_api_key,
        base_url=settings.gemini_base_url,
        model_info={
            "vision": False,
            "function_calling": True,
            "json_output": True,
            "family": "unknown",
            "structured_output": False,
        },
    )


class FallbackChatCompletionClient(ChatCompletionClient):
    """Wraps a primary + secondary ChatCompletionClient. Any call to
    `create`/`create_stream` is attempted on the primary; on failure it
    logs a warning and retries once on the secondary."""

    def __init__(self, primary: ChatCompletionClient, secondary: ChatCompletionClient | None):
        self._primary = primary
        self._secondary = secondary

    async def create(
        self,
        messages: Sequence[LLMMessage],
        *,
        tools: Sequence[Tool | ToolSchema] = (),
        **kwargs: Any,
    ) -> CreateResult:
        try:
            return await self._primary.create(messages, tools=tools, **kwargs)
        except Exception as exc:  # noqa: BLE001 - intentional broad catch for failover
            if self._secondary is None:
                raise
            logger.warning("Primary LLM failed (%s); falling back to secondary.", exc)
            return await self._secondary.create(messages, tools=tools, **kwargs)

    async def create_stream(
        self,
        messages: Sequence[LLMMessage],
        *,
        tools: Sequence[Tool | ToolSchema] = (),
        **kwargs: Any,
    ) -> AsyncGenerator[str | CreateResult, None]:
        client = self._primary
        try:
            # Probe the primary lazily: if it raises before yielding anything
            # we haven't streamed partial output to the user yet, so it's
            # still safe to fail over.
            agen = client.create_stream(messages, tools=tools, **kwargs)
            first = await agen.__anext__()
        except StopAsyncIteration:
            return
        except Exception as exc:  # noqa: BLE001
            if self._secondary is None:
                raise
            logger.warning("Primary LLM stream failed (%s); falling back to secondary.", exc)
            client = self._secondary
            agen = client.create_stream(messages, tools=tools, **kwargs)
            first = await agen.__anext__()

        yield first
        async for item in agen:
            yield item

    # --- passthrough / delegate to primary for the remaining interface ---
    def actual_usage(self):
        return self._primary.actual_usage()

    def total_usage(self):
        return self._primary.total_usage()

    def count_tokens(self, messages, *, tools=()):
        return self._primary.count_tokens(messages, tools=tools)

    def remaining_tokens(self, messages, *, tools=()):
        return self._primary.remaining_tokens(messages, tools=tools)

    @property
    def capabilities(self):
        return self._primary.capabilities

    @property
    def model_info(self):
        return self._primary.model_info

    async def close(self) -> None:
        await self._primary.close()
        if self._secondary is not None:
            await self._secondary.close()


def get_model_client() -> ChatCompletionClient:
    """Returns the model client the agents should use: Groq primary,
    Gemini fallback. Raises a clear error if neither key is configured."""
    primary = _groq_client()
    secondary = _gemini_client()

    if primary is None and secondary is None:
        raise RuntimeError(
            "No LLM provider configured. Set GROQ_API_KEY and/or GEMINI_API_KEY "
            "in your environment or .env file. Both have free tiers — see "
            "docs/RUNBOOK.md for how to obtain them."
        )

    if primary is None:
        logger.warning("GROQ_API_KEY not set; using Gemini as the sole provider.")
        return secondary  # type: ignore[return-value]

    return FallbackChatCompletionClient(primary, secondary)
