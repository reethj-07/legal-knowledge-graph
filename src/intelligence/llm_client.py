"""
Shared LLM client factory.

Returns an OpenAI-compatible client configured for whichever provider
is set in config (OpenAI or Gemini via Google's OpenAI-compatible endpoint).
"""

from __future__ import annotations

import logging

from src.config import LLM_API_KEY, LLM_BASE_URL

log = logging.getLogger(__name__)

_client = None


def get_llm_client():
    """Get a cached OpenAI-compatible client. Raises if no API key is set."""
    global _client
    if not LLM_API_KEY:
        raise RuntimeError("No LLM API key configured (set GEMINI_API_KEY or OPENAI_API_KEY)")
    if _client is None:
        from openai import OpenAI
        kwargs = {"api_key": LLM_API_KEY}
        if LLM_BASE_URL:
            kwargs["base_url"] = LLM_BASE_URL
        _client = OpenAI(**kwargs)
        log.info("LLM client initialized (base_url=%s)", LLM_BASE_URL or "default")
    return _client


def is_llm_available() -> bool:
    """Check if an LLM API key is configured."""
    return bool(LLM_API_KEY)
