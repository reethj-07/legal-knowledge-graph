"""
Natural-language to Cypher translation — the core intelligence component.

This is NOT just a simple API call. The pipeline implements:

1. **Intent Classification**: Detect what the user is asking about
   (section lookup, amendment diff, rules, cross-references, general search)
2. **Template Matching**: Fast, deterministic path for common patterns
3. **Schema-Aware LLM Generation**: Full graph schema + 10 few-shot examples
4. **Query Validation**: Syntax check via Neo4j EXPLAIN before execution
5. **Self-Correction Loop**: If LLM-generated Cypher fails validation,
   re-prompt with the error message for a second attempt
6. **Multi-hop Enrichment**: For section-specific queries, automatically
   fetch cross-referenced sections for richer context
7. **Graceful Fallback**: keyword search if all else fails
"""

from __future__ import annotations

import logging
import re
from typing import Any

from neo4j import Driver

from src.config import LLM_MODEL
from src.intelligence.llm_client import get_llm_client, is_llm_available
from src.intelligence.schema_prompt import build_system_prompt
from src.queries.cypher_templates import TEMPLATES

log = logging.getLogger(__name__)

# Maximum self-correction attempts before falling back
_MAX_RETRIES = 2


# ---------------------------------------------------------------------------
# Intent classification
# ---------------------------------------------------------------------------

class QueryIntent:
    SECTION_LOOKUP = "section_lookup"
    AMENDMENT_QUERY = "amendment_query"
    AMENDMENT_DIFF = "amendment_diff"
    AMENDMENT_INSERTION = "amendment_insertion"
    AMENDMENT_DELETION = "amendment_deletion"
    RULE_QUERY = "rule_query"
    FULL_CONTEXT = "full_context"
    CROSS_REFERENCE = "cross_reference"
    KEYWORD_SEARCH = "keyword_search"
    STATISTICS = "statistics"
    GENERAL = "general"


def classify_intent(question: str) -> tuple[str, dict[str, Any]]:
    """Classify the user's intent and extract key entities.

    Returns (intent, extracted_entities) where entities may include
    section_number, keyword, etc.
    """
    q = question.lower()
    entities: dict[str, Any] = {}

    sec_num = _extract_section_number(question)
    if sec_num:
        entities["section_number"] = sec_num

    keyword = _extract_keyword(question)
    if keyword:
        entities["keyword"] = keyword

    if sec_num:
        if any(w in q for w in ["insert", "added", "new clause", "new proviso", "new sub-section"]):
            return QueryIntent.AMENDMENT_INSERTION, entities
        if any(w in q for w in ["delet", "omit", "removed", "struck"]):
            return QueryIntent.AMENDMENT_DELETION, entities
        if any(w in q for w in ["substitut", "replac", "diff", "changed from", "old text", "new text", "before and after"]):
            return QueryIntent.AMENDMENT_DIFF, entities
        if any(w in q for w in ["amend", "changed", "modified", "alter"]):
            return QueryIntent.AMENDMENT_QUERY, entities
        if any(w in q for w in ["rule", "regulation", "procedure"]):
            return QueryIntent.RULE_QUERY, entities
        if any(w in q for w in ["refer", "cross-ref", "related section", "linked"]):
            return QueryIntent.CROSS_REFERENCE, entities
        if any(w in q for w in ["explain", "context", "detail", "full", "everything", "complete"]):
            return QueryIntent.FULL_CONTEXT, entities
        if any(w in q for w in ["current", "version", "effective", "what is", "show me section", "text of"]):
            return QueryIntent.SECTION_LOOKUP, entities
        return QueryIntent.FULL_CONTEXT, entities

    if any(w in q for w in ["stat", "count", "how many", "total"]):
        return QueryIntent.STATISTICS, entities

    if keyword:
        return QueryIntent.KEYWORD_SEARCH, entities

    return QueryIntent.GENERAL, entities


# ---------------------------------------------------------------------------
# Entity extraction
# ---------------------------------------------------------------------------

def _extract_section_number(question: str) -> str | None:
    m = re.search(r"section\s+(\d+[A-Z]?(?:-[A-Z])?)", question, re.IGNORECASE)
    return m.group(1) if m else None


def _extract_keyword(question: str) -> str | None:
    for pattern in [
        r"about\s+['\"]?(.+?)['\"]?\s*\??$",
        r"related to\s+['\"]?(.+?)['\"]?\s*\??$",
        r"regarding\s+['\"]?(.+?)['\"]?\s*\??$",
        r"sections?\s+(?:on|about|for)\s+['\"]?(.+?)['\"]?\s*\??$",
        r"(?:find|search|show|list)\s+(?:all\s+)?(?:sections?\s+)?(?:on|about|for|with)\s+['\"]?(.+?)['\"]?\s*\??$",
    ]:
        m = re.search(pattern, question, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


# ---------------------------------------------------------------------------
# Template matching (intent-driven)
# ---------------------------------------------------------------------------

_INTENT_TO_TEMPLATE: dict[str, str] = {
    QueryIntent.SECTION_LOOKUP: "current_version",
    QueryIntent.AMENDMENT_QUERY: "amendments_for_section",
    QueryIntent.RULE_QUERY: "rules_for_section",
    QueryIntent.FULL_CONTEXT: "section_full_context",
    QueryIntent.CROSS_REFERENCE: "cross_reference_chain",
    QueryIntent.AMENDMENT_DIFF: "substitutions_with_diff",
    QueryIntent.AMENDMENT_INSERTION: "insertions",
    QueryIntent.AMENDMENT_DELETION: "deletions",
    QueryIntent.KEYWORD_SEARCH: "search_sections",
    QueryIntent.STATISTICS: "graph_stats",
}


def _match_template(intent: str, entities: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """Map a classified intent to a pre-built Cypher template."""
    template_name = _INTENT_TO_TEMPLATE.get(intent)
    if not template_name or template_name not in TEMPLATES:
        return None

    params: dict[str, Any] = {}
    if "section_number" in entities:
        params["section_number"] = entities["section_number"]
    if "keyword" in entities:
        params["keyword"] = entities["keyword"]

    # Some templates require specific params
    if template_name in ("current_version", "amendments_for_section", "rules_for_section",
                         "section_full_context", "cross_reference_chain") and "section_number" not in params:
        return None
    if template_name == "search_sections" and "keyword" not in params:
        return None

    return template_name, params


# ---------------------------------------------------------------------------
# LLM Cypher generation with self-correction
# ---------------------------------------------------------------------------

def _validate_cypher(driver: Driver, cypher: str) -> tuple[bool, str]:
    """Validate Cypher via EXPLAIN. Returns (is_valid, error_message)."""
    try:
        with driver.session() as session:
            session.run(f"EXPLAIN {cypher}")
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _clean_llm_cypher(raw: str) -> str:
    """Strip markdown fences and language tags from LLM output."""
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines)
    raw = raw.strip("`").strip()
    if raw.lower().startswith("cypher"):
        raw = raw[6:].strip()
    return raw


def _llm_generate_cypher(
    question: str,
    driver: Driver | None = None,
    prior_attempt: str | None = None,
    error_msg: str | None = None,
) -> str | None:
    """Call the LLM to generate Cypher. Supports self-correction on retry."""
    try:
        client = get_llm_client()
        system_prompt = build_system_prompt()

        messages = [{"role": "system", "content": system_prompt}]

        if prior_attempt and error_msg:
            # Self-correction: include the failed attempt and error
            messages.append({"role": "user", "content": question})
            messages.append({
                "role": "assistant",
                "content": prior_attempt,
            })
            messages.append({
                "role": "user",
                "content": (
                    f"The above Cypher query failed with error:\n{error_msg}\n\n"
                    "Please fix the query and return only the corrected Cypher."
                ),
            })
        else:
            messages.append({"role": "user", "content": question})

        resp = client.chat.completions.create(
            model=LLM_MODEL,
            temperature=0,
            messages=messages,
        )
        return _clean_llm_cypher(resp.choices[0].message.content or "")
    except Exception:
        log.exception("LLM Cypher generation failed")
        return None


def _extract_params(question: str, cypher: str) -> dict[str, Any]:
    """Extract parameter values from the question to bind to the Cypher query."""
    params: dict[str, Any] = {}
    sec_num = _extract_section_number(question)
    if sec_num and "$section_number" in cypher:
        params["section_number"] = sec_num
    kw = _extract_keyword(question)
    if kw and "$keyword" in cypher:
        params["keyword"] = kw
    return params


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_cypher(
    question: str,
    driver: Driver | None = None,
) -> tuple[str, dict[str, Any], str]:
    """Generate a Cypher query from a natural-language question.

    Returns (cypher, params, method) where method describes the generation
    strategy used: 'template', 'llm', 'llm_corrected', or 'fallback'.
    """
    # Step 1: Classify intent
    intent, entities = classify_intent(question)
    log.info("Intent: %s, Entities: %s", intent, entities)

    # Step 2: Try deterministic template matching
    template_match = _match_template(intent, entities)
    if template_match:
        name, params = template_match
        return TEMPLATES[name], params, "template"

    # Step 3: LLM generation with self-correction loop
    if is_llm_available():
        cypher = _llm_generate_cypher(question, driver)

        if cypher and driver:
            is_valid, error_msg = _validate_cypher(driver, cypher)

            if not is_valid:
                log.warning("LLM Cypher failed validation: %s — retrying with self-correction", error_msg)
                # Self-correction: re-prompt with the error
                for attempt in range(_MAX_RETRIES):
                    corrected = _llm_generate_cypher(question, driver, cypher, error_msg)
                    if corrected:
                        is_valid, error_msg = _validate_cypher(driver, corrected)
                        if is_valid:
                            params = _extract_params(question, corrected)
                            return corrected, params, "llm_corrected"
                        cypher = corrected
                    else:
                        break
                log.warning("Self-correction exhausted after %d retries", _MAX_RETRIES)

            elif is_valid:
                params = _extract_params(question, cypher)
                return cypher, params, "llm"

        elif cypher:
            params = _extract_params(question, cypher)
            return cypher, params, "llm"

    # Step 4: Fallback to keyword search
    keyword = _extract_keyword(question) or question[:50]
    return TEMPLATES["search_sections"], {"keyword": keyword}, "fallback"


def enrich_with_cross_references(
    driver: Driver,
    section_number: str,
    primary_results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fetch cross-referenced sections to enrich a response.

    This implements multi-hop reasoning: given results about section X,
    automatically fetch the sections that X refers to, giving the LLM
    richer context for generating a complete answer.
    """
    try:
        with driver.session() as session:
            result = session.run(
                """
                MATCH (s:Section {number: $sec_num})-[:REFERS_TO]->(ref:Section)
                RETURN ref.number AS section_number,
                       ref.title AS title,
                       ref.current_text AS current_text
                LIMIT 5
                """,
                sec_num=section_number,
            )
            refs = [dict(r) for r in result]
    except Exception:
        log.exception("Cross-reference enrichment failed")
        refs = []

    if refs:
        for r in refs:
            r["_source"] = "cross_reference"
        primary_results.extend(refs)

    return primary_results
