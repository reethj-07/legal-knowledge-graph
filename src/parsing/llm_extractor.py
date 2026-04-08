"""
LLM-assisted structured extraction for legal documents.

Uses OpenAI models to refine and enrich parsed data — e.g., classifying
amendment types, extracting definitions, and resolving cross-references
that regex alone cannot handle reliably.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from openai import OpenAI

from src.config import OPENAI_API_KEY, OPENAI_MODEL

log = logging.getLogger(__name__)

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not set — LLM extraction unavailable")
    if _client is None:
        _client = OpenAI(api_key=OPENAI_API_KEY)
    return _client


def extract_definitions(section_text: str) -> list[dict[str, str]]:
    """Extract legal definitions from a definitions section (e.g. Section 2)."""
    try:
        client = _get_client()
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a legal document parser. Extract all defined terms "
                        "and their meanings from the following section text. Return "
                        'JSON: {"definitions": [{"term": "...", "meaning": "..."}]}'
                    ),
                },
                {"role": "user", "content": section_text[:8000]},
            ],
        )
        content = resp.choices[0].message.content or "{}"
        data = json.loads(content)
        return data.get("definitions", [])
    except Exception:
        log.exception("Failed to extract definitions via LLM")
        return []


def classify_amendment_directive(directive_text: str) -> dict[str, str]:
    """Use an LLM to classify an amendment directive into structured fields."""
    try:
        client = _get_client()
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a legal amendment parser. Given an amendment directive "
                        "from an Indian amendment act, classify it.\n"
                        "Return JSON with:\n"
                        '  "target_section": section number being amended,\n'
                        '  "amendment_type": one of SUBSTITUTION|INSERTION|DELETION|OMISSION|NEW_SECTION,\n'
                        '  "target_element": what is being changed (section/sub-section/clause/proviso/words),\n'
                        '  "old_text": original text being replaced (if applicable),\n'
                        '  "new_text": new text being introduced (if applicable),\n'
                        '  "description": one-line summary of the change'
                    ),
                },
                {"role": "user", "content": directive_text[:4000]},
            ],
        )
        content = resp.choices[0].message.content or "{}"
        return json.loads(content)
    except Exception:
        log.exception("Failed to classify amendment via LLM")
        return {}


def generate_section_summary(section_data: dict[str, Any]) -> str:
    """Generate a plain-English summary of a section for the graph."""
    try:
        client = _get_client()
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Summarize the following legal section in 2-3 sentences. "
                        "Focus on what the section mandates or permits."
                    ),
                },
                {"role": "user", "content": json.dumps(section_data)[:6000]},
            ],
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception:
        log.exception("Failed to generate section summary via LLM")
        return ""
