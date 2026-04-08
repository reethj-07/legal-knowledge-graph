"""
Apply parsed amendment directives to update Section nodes in Neo4j.

For each amendment:
 - SUBSTITUTION with text: replace old_text with new_text in current_text
 - SUBSTITUTION without text: annotate the section
 - INSERTION: annotate the section with the insertion description
 - OMISSION: remove old_text from current_text
 - DELETION: remove old_text from current_text
 - NEW_SECTION: mark the section as inserted
"""

from __future__ import annotations

import logging

from neo4j import Driver

log = logging.getLogger(__name__)


def apply_amendments(driver: Driver) -> dict[str, int]:
    """Walk all Amendment nodes and update their linked Sections.

    Returns a counter of how many amendments of each type were applied.
    """
    stats: dict[str, int] = {
        "SUBSTITUTION_applied": 0,
        "SUBSTITUTION_annotated": 0,
        "INSERTION": 0,
        "OMISSION": 0,
        "DELETION": 0,
        "NEW_SECTION": 0,
    }

    with driver.session() as s:
        result = s.run(
            """
            MATCH (sec:Section)-[:AMENDED_BY]->(am:Amendment)-[:DEFINED_IN]->(aa:AmendmentAct)
            RETURN sec.uid AS sec_uid,
                   sec.current_text AS current_text,
                   am.uid AS am_uid,
                   am.type AS am_type,
                   am.old_text AS old_text,
                   am.new_text AS new_text,
                   am.description AS description,
                   aa.name AS act_name
            """
        )
        amendments = list(result)

    with driver.session() as s:
        for record in amendments:
            sec_uid = record["sec_uid"]
            am_type = record["am_type"]
            current = record["current_text"] or ""
            old_text = (record["old_text"] or "").strip()
            new_text = (record["new_text"] or "").strip()
            description = record["description"] or ""

            updated = current

            if am_type == "SUBSTITUTION" and old_text and new_text:
                if old_text in current:
                    updated = current.replace(old_text, new_text, 1)
                    stats["SUBSTITUTION_applied"] += 1
                else:
                    updated = current + f"\n\n[AMENDMENT — {description}]"
                    stats["SUBSTITUTION_annotated"] += 1

            elif am_type == "SUBSTITUTION":
                updated = current + f"\n\n[AMENDMENT — {description}]"
                stats["SUBSTITUTION_annotated"] += 1

            elif am_type == "INSERTION":
                updated = current + f"\n\n[INSERTED by Amendment Act: {description}]"
                stats["INSERTION"] += 1

            elif am_type in ("OMISSION", "DELETION") and old_text:
                if old_text in current:
                    updated = current.replace(old_text, "", 1).strip()
                else:
                    updated = current + f"\n\n[{am_type}: {description}]"
                stats[am_type] += 1

            elif am_type in ("OMISSION", "DELETION"):
                updated = current + f"\n\n[{am_type}: {description}]"
                stats[am_type] = stats.get(am_type, 0) + 1

            elif am_type == "NEW_SECTION":
                s.run(
                    """
                    MATCH (sec:Section {uid: $uid})
                    SET sec.is_inserted = true,
                        sec.current_text = sec.current_text +
                            '\n\n[This section was inserted by ' + $act_name + ']'
                    """,
                    uid=sec_uid,
                    act_name=record["act_name"],
                )
                stats["NEW_SECTION"] += 1
                continue

            else:
                updated = current + f"\n\n[AMENDMENT ({am_type}): {description}]"
                stats[am_type] = stats.get(am_type, 0) + 1

            s.run(
                "MATCH (sec:Section {uid: $uid}) SET sec.current_text = $text",
                uid=sec_uid,
                text=updated[:15000],
            )

    total = sum(stats.values())
    log.info("Applied %d amendments: %s", total, stats)
    return stats
