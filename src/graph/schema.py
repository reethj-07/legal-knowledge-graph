"""
Neo4j schema creation: constraints, indexes, and graph initialization.
"""

from __future__ import annotations

import logging

from neo4j import GraphDatabase, Driver

from src.config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD

log = logging.getLogger(__name__)

CONSTRAINTS = [
    "CREATE CONSTRAINT act_name IF NOT EXISTS FOR (a:Act) REQUIRE a.name IS UNIQUE",
    "CREATE CONSTRAINT chapter_id IF NOT EXISTS FOR (c:Chapter) REQUIRE c.uid IS UNIQUE",
    "CREATE CONSTRAINT section_id IF NOT EXISTS FOR (s:Section) REQUIRE s.uid IS UNIQUE",
    "CREATE CONSTRAINT subsection_id IF NOT EXISTS FOR (ss:SubSection) REQUIRE ss.uid IS UNIQUE",
    "CREATE CONSTRAINT amendment_id IF NOT EXISTS FOR (am:Amendment) REQUIRE am.uid IS UNIQUE",
    "CREATE CONSTRAINT amendment_act_name IF NOT EXISTS FOR (aa:AmendmentAct) REQUIRE aa.name IS UNIQUE",
    "CREATE CONSTRAINT rule_id IF NOT EXISTS FOR (r:Rule) REQUIRE r.uid IS UNIQUE",
    "CREATE CONSTRAINT ruleset_name IF NOT EXISTS FOR (rs:RuleSet) REQUIRE rs.name IS UNIQUE",
    "CREATE CONSTRAINT definition_uid IF NOT EXISTS FOR (d:Definition) REQUIRE d.uid IS UNIQUE",
    "CREATE CONSTRAINT proviso_uid IF NOT EXISTS FOR (p:Proviso) REQUIRE p.uid IS UNIQUE",
    "CREATE CONSTRAINT explanation_uid IF NOT EXISTS FOR (e:Explanation) REQUIRE e.uid IS UNIQUE",
]

INDEXES = [
    "CREATE INDEX section_number IF NOT EXISTS FOR (s:Section) ON (s.number)",
    "CREATE INDEX section_title IF NOT EXISTS FOR (s:Section) ON (s.title)",
    "CREATE INDEX chapter_number IF NOT EXISTS FOR (c:Chapter) ON (c.number)",
    "CREATE INDEX rule_number IF NOT EXISTS FOR (r:Rule) ON (r.number)",
    "CREATE INDEX amendment_type IF NOT EXISTS FOR (am:Amendment) ON (am.type)",
]

ALL_LABELS = [
    "Act", "Chapter", "Section", "SubSection", "Proviso", "Explanation",
    "Amendment", "AmendmentAct", "Rule", "RuleSet", "Definition",
]


def get_driver() -> Driver:
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))


def create_schema(driver: Driver) -> None:
    """Create all constraints and indexes."""
    with driver.session() as session:
        for stmt in CONSTRAINTS:
            session.run(stmt)
        for stmt in INDEXES:
            session.run(stmt)
    log.info("Created %d constraints and %d indexes", len(CONSTRAINTS), len(INDEXES))


def clear_graph(driver: Driver) -> None:
    """Delete all nodes and relationships (for re-ingestion)."""
    with driver.session() as session:
        session.run("MATCH (n) DETACH DELETE n")
    log.info("Graph cleared")


def verify_graph(driver: Driver) -> dict[str, int]:
    """Return node/relationship counts for verification."""
    counts: dict[str, int] = {}
    with driver.session() as session:
        for label in ALL_LABELS:
            result = session.run(f"MATCH (n:{label}) RETURN count(n) AS c")
            counts[label] = result.single()["c"]
        result = session.run("MATCH ()-[r]->() RETURN count(r) AS c")
        counts["_relationships"] = result.single()["c"]
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    driver = get_driver()
    try:
        create_schema(driver)
        counts = verify_graph(driver)
        print("Current graph:", counts)
    finally:
        driver.close()
