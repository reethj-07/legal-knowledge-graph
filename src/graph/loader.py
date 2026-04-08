"""
Load parsed JSON data into the Neo4j knowledge graph.

Creates nodes for Act, Chapters, Sections, SubSections, Amendments,
Rules, and Definitions with all the appropriate relationships.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from neo4j import Driver

from src.config import PARSED_DIR

log = logging.getLogger(__name__)


def load_act(driver: Driver, json_path: Path | None = None) -> None:
    """Load the parsed Companies Act into Neo4j."""
    path = json_path or (PARSED_DIR / "companies_act_2013.json")
    data = json.loads(path.read_text(encoding="utf-8"))

    with driver.session() as s:
        s.run(
            """
            MERGE (a:Act {name: $name})
            SET a.year = $year,
                a.full_title = $full_title
            """,
            name=data["name"],
            year=data["year"],
            full_title=data["full_title"],
        )

        for ch in data["chapters"]:
            ch_uid = f"ch_{ch['number']}"
            s.run(
                """
                MERGE (c:Chapter {uid: $uid})
                SET c.number = $number,
                    c.roman = $roman,
                    c.title = $title
                WITH c
                MATCH (a:Act {name: $act_name})
                MERGE (a)-[:CONTAINS_CHAPTER {order: $order}]->(c)
                """,
                uid=ch_uid,
                number=ch["number"],
                roman=ch["roman"],
                title=ch["title"],
                act_name=data["name"],
                order=ch["number"],
            )

            for sec in ch["sections"]:
                sec_uid = f"sec_{sec['number']}"
                s.run(
                    """
                    MERGE (sec:Section {uid: $uid})
                    SET sec.number = $number,
                        sec.title = $title,
                        sec.original_text = $text,
                        sec.current_text = $text,
                        sec.is_omitted = $is_omitted,
                        sec.is_inserted = false,
                        sec.chapter_num = $chapter_num
                    WITH sec
                    MATCH (c:Chapter {uid: $ch_uid})
                    MERGE (c)-[:CONTAINS_SECTION]->(sec)
                    """,
                    uid=sec_uid,
                    number=sec["number"],
                    title=sec["title"],
                    text=sec["full_text"][:15000],
                    is_omitted=sec["is_omitted"],
                    chapter_num=ch["number"],
                    ch_uid=ch_uid,
                )

                for ss in sec.get("subsections", []):
                    ss_uid = f"ss_{sec['number']}_{ss['number']}"
                    s.run(
                        """
                        MERGE (ss:SubSection {uid: $uid})
                        SET ss.number = $number,
                            ss.text = $text,
                            ss.parent_section = $parent
                        WITH ss
                        MATCH (sec:Section {uid: $sec_uid})
                        MERGE (sec)-[:HAS_SUBSECTION {order: toInteger($number)}]->(ss)
                        """,
                        uid=ss_uid,
                        number=ss["number"],
                        text=ss["text"][:8000],
                        parent=sec["number"],
                        sec_uid=sec_uid,
                    )

                for prov_idx, prov_text in enumerate(sec.get("provisos", [])):
                    prov_uid = f"prov_{sec['number']}_{prov_idx}"
                    s.run(
                        """
                        MERGE (p:Proviso {uid: $uid})
                        SET p.text = $text, p.order_num = $order_num
                        WITH p
                        MATCH (sec:Section {uid: $sec_uid})
                        MERGE (sec)-[:HAS_PROVISO {order: $order_num}]->(p)
                        """,
                        uid=prov_uid,
                        text=prov_text[:5000],
                        order_num=prov_idx,
                        sec_uid=sec_uid,
                    )

                for expl_idx, expl_text in enumerate(sec.get("explanations", [])):
                    expl_uid = f"expl_{sec['number']}_{expl_idx}"
                    s.run(
                        """
                        MERGE (e:Explanation {uid: $uid})
                        SET e.text = $text
                        WITH e
                        MATCH (sec:Section {uid: $sec_uid})
                        MERGE (sec)-[:HAS_EXPLANATION]->(e)
                        """,
                        uid=expl_uid,
                        text=expl_text[:5000],
                        sec_uid=sec_uid,
                    )

        # Cross-reference edges (only link sections that exist)
        for ch in data["chapters"]:
            for sec in ch["sections"]:
                sec_uid = f"sec_{sec['number']}"
                for ref in sec.get("cross_references", []):
                    ref_uid = f"sec_{ref}"
                    s.run(
                        """
                        MATCH (a:Section {uid: $from_uid})
                        MATCH (b:Section {uid: $to_uid})
                        MERGE (a)-[:REFERS_TO]->(b)
                        """,
                        from_uid=sec_uid,
                        to_uid=ref_uid,
                    )

    total_sections = sum(len(ch["sections"]) for ch in data["chapters"])
    log.info("Loaded Act: %d chapters, %d sections", len(data["chapters"]), total_sections)


def load_amendments(driver: Driver, json_path: Path | None = None) -> None:
    """Load the parsed Amendment Act directives into Neo4j."""
    path = json_path or (PARSED_DIR / "amendment_act_2026.json")
    data = json.loads(path.read_text(encoding="utf-8"))

    linked = 0
    orphaned = 0

    with driver.session() as s:
        s.run(
            """
            MERGE (aa:AmendmentAct {name: $name})
            SET aa.year = $year, aa.full_title = $full_title
            """,
            name=data["name"],
            year=data["year"],
            full_title=data["full_title"],
        )

        for i, d in enumerate(data["directives"]):
            am_uid = f"am_{d['amendment_section']}_{i}"
            target_uid = f"sec_{d['target_section']}"

            s.run(
                """
                MERGE (am:Amendment {uid: $uid})
                SET am.type = $type,
                    am.description = $description,
                    am.amendment_section = $amendment_section,
                    am.old_text = $old_text,
                    am.new_text = $new_text,
                    am.target_subsection = $target_sub,
                    am.target_clause = $target_clause
                WITH am
                MATCH (aa:AmendmentAct {name: $act_name})
                MERGE (am)-[:DEFINED_IN]->(aa)
                """,
                uid=am_uid,
                type=d["amendment_type"],
                description=d["description"],
                amendment_section=d["amendment_section"],
                old_text=d.get("old_text", ""),
                new_text=d.get("new_text", ""),
                target_sub=d.get("target_subsection", ""),
                target_clause=d.get("target_clause", ""),
                act_name=data["name"],
            )

            # Create AMENDED_BY plus typed relationship (SUBSTITUTES/INSERTS/DELETES)
            am_type = d["amendment_type"]
            typed_rel = {
                "SUBSTITUTION": "SUBSTITUTES",
                "INSERTION": "INSERTS",
                "DELETION": "DELETES",
                "OMISSION": "DELETES",
                "NEW_SECTION": "INSERTS",
            }.get(am_type, "AMENDED_BY")

            result = s.run(
                """
                MATCH (sec:Section {uid: $target_uid})
                MATCH (am:Amendment {uid: $am_uid})
                MERGE (sec)-[:AMENDED_BY]->(am)
                RETURN sec.uid AS linked
                """,
                target_uid=target_uid,
                am_uid=am_uid,
            )
            if result.single():
                # Also create the typed relationship for specific traversal
                s.run(
                    f"""
                    MATCH (sec:Section {{uid: $target_uid}})
                    MATCH (am:Amendment {{uid: $am_uid}})
                    MERGE (sec)-[:{typed_rel}]->(am)
                    """,
                    target_uid=target_uid,
                    am_uid=am_uid,
                )
                linked += 1
            else:
                orphaned += 1

    log.info(
        "Loaded %d amendments (%d linked to sections, %d orphaned)",
        len(data["directives"]), linked, orphaned,
    )


def load_rules(driver: Driver, json_path: Path | None = None) -> None:
    """Load the parsed Companies Rules into Neo4j."""
    path = json_path or (PARSED_DIR / "companies_rules_2014.json")
    data = json.loads(path.read_text(encoding="utf-8"))

    with driver.session() as s:
        s.run(
            """
            MERGE (rs:RuleSet {name: $name})
            SET rs.year = $year
            """,
            name=data["name"],
            year=data["year"],
        )

        for r in data["rules"]:
            rule_uid = f"rule_{r['number']}"
            source_uid = f"sec_{r['source_section']}"

            s.run(
                """
                MERGE (rule:Rule {uid: $uid})
                SET rule.number = $number,
                    rule.title = $title,
                    rule.text = $text,
                    rule.source_section = $source_section
                WITH rule
                MATCH (rs:RuleSet {name: $rs_name})
                MERGE (rs)-[:CONTAINS_RULE]->(rule)
                """,
                uid=rule_uid,
                number=r["number"],
                title=r["title"],
                text=r["text"][:8000],
                source_section=r["source_section"],
                rs_name=data["name"],
            )

            s.run(
                """
                MATCH (rule:Rule {uid: $rule_uid})
                MATCH (sec:Section {uid: $sec_uid})
                MERGE (rule)-[:DERIVED_RULE]->(sec)
                MERGE (sec)-[:GOVERNED_BY_RULE]->(rule)
                """,
                rule_uid=rule_uid,
                sec_uid=source_uid,
            )

    log.info("Loaded %d rules", len(data["rules"]))


def load_all(driver: Driver) -> None:
    """Load all parsed data into Neo4j."""
    load_act(driver)
    load_amendments(driver)
    load_rules(driver)
