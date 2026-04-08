"""
Query engine that executes Cypher against Neo4j and returns structured results.
"""

from __future__ import annotations

from typing import Any

from neo4j import Driver

from src.queries.cypher_templates import TEMPLATES


def execute_query(
    driver: Driver,
    template_name: str,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Run a named template query and return result records as dicts."""
    cypher = TEMPLATES.get(template_name)
    if cypher is None:
        raise ValueError(f"Unknown template: {template_name}. Available: {list(TEMPLATES)}")

    with driver.session() as session:
        result = session.run(cypher, **(params or {}))
        return [dict(record) for record in result]


def execute_raw_cypher(
    driver: Driver,
    cypher: str,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Run arbitrary Cypher and return records as dicts."""
    with driver.session() as session:
        result = session.run(cypher, **(params or {}))
        return [dict(record) for record in result]


def get_current_version(driver: Driver, section_number: str) -> dict[str, Any] | None:
    """Convenience: get the current version of a section."""
    rows = execute_query(driver, "current_version", {"section_number": section_number})
    return rows[0] if rows else None


def get_amendments(driver: Driver, section_number: str) -> list[dict[str, Any]]:
    """Convenience: get all amendments for a section."""
    return execute_query(driver, "amendments_for_section", {"section_number": section_number})


def get_rules(driver: Driver, section_number: str) -> list[dict[str, Any]]:
    """Convenience: get rules applicable under a section."""
    return execute_query(driver, "rules_for_section", {"section_number": section_number})


def get_full_context(driver: Driver, section_number: str) -> dict[str, Any] | None:
    """Convenience: get full context for a section."""
    rows = execute_query(driver, "section_full_context", {"section_number": section_number})
    return rows[0] if rows else None


def search_sections(driver: Driver, keyword: str) -> list[dict[str, Any]]:
    """Convenience: search sections by keyword."""
    return execute_query(driver, "search_sections", {"keyword": keyword})


def get_graph_stats(driver: Driver) -> dict[str, Any] | None:
    """Convenience: get graph statistics."""
    rows = execute_query(driver, "graph_stats")
    return rows[0] if rows else None
