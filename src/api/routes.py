"""
API routes for the Legal Knowledge Graph.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from src.queries.query_engine import (
    execute_query,
    execute_raw_cypher,
    get_amendments,
    get_current_version,
    get_full_context,
    get_graph_stats,
    get_rules,
    search_sections,
)
from src.intelligence.text_to_cypher import generate_cypher, enrich_with_cross_references, classify_intent
from src.intelligence.response_generator import generate_response

router = APIRouter()


def _driver(request: Request):
    return request.app.state.driver


# --- Structured endpoints ---------------------------------------------------

@router.get("/section/{section_number}")
def section_current_version(section_number: str, request: Request) -> dict[str, Any]:
    """Get the current effective version of a section."""
    result = get_current_version(_driver(request), section_number)
    if not result:
        raise HTTPException(status_code=404, detail=f"Section {section_number} not found")
    return result


@router.get("/section/{section_number}/amendments")
def section_amendments(section_number: str, request: Request) -> list[dict[str, Any]]:
    """Get all amendments affecting a section."""
    return get_amendments(_driver(request), section_number)


@router.get("/section/{section_number}/rules")
def section_rules(section_number: str, request: Request) -> list[dict[str, Any]]:
    """Get rules applicable under a section."""
    return get_rules(_driver(request), section_number)


@router.get("/section/{section_number}/context")
def section_full_context(section_number: str, request: Request) -> dict[str, Any]:
    """Get full context for a section: text, amendments, rules, references."""
    result = get_full_context(_driver(request), section_number)
    if not result:
        raise HTTPException(status_code=404, detail=f"Section {section_number} not found")
    return result


@router.get("/search")
def search(keyword: str, request: Request) -> list[dict[str, Any]]:
    """Search sections by keyword in title or text."""
    return search_sections(_driver(request), keyword)


@router.get("/stats")
def stats(request: Request) -> dict[str, Any]:
    """Get graph statistics."""
    result = get_graph_stats(_driver(request))
    return result or {}


# --- Natural language query endpoint ----------------------------------------

class NLQuery(BaseModel):
    question: str


@router.post("/query")
def natural_language_query(body: NLQuery, request: Request) -> dict[str, Any]:
    """Answer a natural-language question about the Companies Act.

    Pipeline:
      1. Classify intent and extract entities
      2. Translate to Cypher (template matching -> LLM with self-correction -> fallback)
      3. Execute the Cypher against Neo4j
      4. Enrich with cross-referenced sections for multi-hop context
      5. Generate a grounded, structured response with citations
    """
    driver = _driver(request)
    cypher, params, method = generate_cypher(body.question, driver)

    try:
        results = execute_raw_cypher(driver, cypher, params)
    except Exception as e:
        return {
            "answer": f"Query execution failed: {e}",
            "cypher": cypher,
            "method": method,
            "sources": [],
        }

    # Multi-hop enrichment: if the query is about a specific section,
    # automatically fetch cross-referenced sections for richer context
    intent, entities = classify_intent(body.question)
    sec_num = entities.get("section_number")
    if sec_num and results:
        results = enrich_with_cross_references(driver, sec_num, results)

    return generate_response(body.question, results, cypher, method)


# --- Raw Cypher endpoint (advanced / demo use only) -------------------------

class CypherQuery(BaseModel):
    cypher: str
    params: dict[str, Any] = Field(default_factory=dict)


@router.post("/cypher")
def run_cypher(body: CypherQuery, request: Request) -> list[dict[str, Any]]:
    """Execute a raw Cypher query (read-only recommended).

    This endpoint is provided for demonstration and debugging purposes.
    In production, restrict access or limit to read-only queries.
    """
    return execute_raw_cypher(_driver(request), body.cypher, body.params)
