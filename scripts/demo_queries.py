"""
Demo script: run sample queries against the knowledge graph.

Usage: python scripts/demo_queries.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.graph.schema import get_driver
from src.queries.query_engine import (
    execute_raw_cypher,
    get_current_version,
    get_amendments,
    get_rules,
    get_full_context,
    search_sections,
    get_graph_stats,
)
from src.intelligence.text_to_cypher import generate_cypher
from src.intelligence.response_generator import generate_response


def main() -> None:
    driver = get_driver()
    try:
        print("=" * 70)
        print("LEGAL KNOWLEDGE GRAPH — Demo Queries")
        print("=" * 70)

        stats = get_graph_stats(driver)
        if not stats or all(v == 0 for v in stats.values()):
            print("\nGraph is empty. Run `python scripts/ingest.py` first.")
            return

        print("\n--- Graph Statistics ---")
        for k, v in stats.items():
            print(f"  {k}: {v}")

        print("\n--- Q1: Current version of Section 135 (CSR) ---")
        result = get_current_version(driver, "135")
        if result:
            print(f"  Section {result['section_number']}: {result['title']}")
            print(f"  Chapter: {result['chapter_roman']} — {result['chapter_title']}")
            text = result.get("current_text", "")
            print(f"  Text preview: {text[:300]}...")
        else:
            print("  Section 135 not found.")

        print("\n--- Q2: Amendments to Section 132 ---")
        amendments = get_amendments(driver, "132")
        if amendments:
            for am in amendments:
                print(f"  [{am['amendment_type']}] {am['description'][:80]}")
                print(f"    Source: {am.get('amendment_act', '')} ({am.get('amendment_year', '')})")
        else:
            print("  No amendments for Section 132.")

        print("\n--- Q3: Rules applicable to Section 7 ---")
        rules = get_rules(driver, "7")
        if rules:
            for r in rules:
                print(f"  Rule {r['rule_number']}: {r['rule_title']} [{r.get('ruleset_name', '')}]")
        else:
            print("  No rules for Section 7.")

        print("\n--- Q4: Full context for Section 2 (Definitions) ---")
        ctx = get_full_context(driver, "2")
        if ctx:
            print(f"  Section {ctx['section_number']}: {ctx['title']}")
            subs = [s for s in ctx.get("subsections", []) if any(s.values())]
            print(f"  Sub-sections: {len(subs)}")
            refs = [r for r in ctx.get("cross_references", []) if any(r.values())]
            print(f"  Cross-references: {len(refs)}")
            amends = [a for a in ctx.get("amendments", []) if any(a.values())]
            print(f"  Amendments: {len(amends)}")
        else:
            print("  Section 2 not found.")

        print("\n--- Q5: Natural Language Query ---")
        question = "What sections deal with corporate social responsibility?"
        cypher, params, method = generate_cypher(question, driver)
        print(f"  Question: {question}")
        print(f"  Method: {method}")
        print(f"  Cypher: {cypher.strip()[:200]}")
        try:
            results = execute_raw_cypher(driver, cypher, params)
            resp = generate_response(question, results, cypher, method)
            print(f"  Sources: {resp['sources']}")
            print(f"  Answer preview: {resp['answer'][:300]}...")
        except Exception as e:
            print(f"  Query failed: {e}")

        print("\n--- Q6: Search for 'director' ---")
        results = search_sections(driver, "director")
        if results:
            for r in results[:5]:
                print(f"  Section {r['section_number']}: {r['title']}")
        else:
            print("  No results.")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
