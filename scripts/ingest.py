"""
Full ingestion pipeline — orchestrates:
  1. Parse PDFs into structured JSON
  2. Create Neo4j schema
  3. Load data into Neo4j
  4. Apply amendments
  5. Verify graph integrity

Usage:
    python scripts/ingest.py              # full pipeline
    python scripts/ingest.py --parse-only # only parse PDFs
    python scripts/ingest.py --load-only  # only load into Neo4j (assumes parsed JSON exists)
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import DATA_DIR, PARSED_DIR, COMPANIES_ACT_PDF, AMENDMENT_ACT_PDF, COMPANIES_RULES_PDF
from src.parsing.act_parser import parse_companies_act, save_parsed_act
from src.parsing.amendment_parser import parse_amendment_act, save_parsed_amendments
from src.parsing.rules_parser import parse_companies_rules, save_parsed_rules
from src.graph.schema import get_driver, create_schema, clear_graph, verify_graph
from src.graph.loader import load_all
from src.graph.amendment_applier import apply_amendments

logging.basicConfig(level=logging.INFO, format="%(name)s | %(message)s")


def step_parse() -> bool:
    """Step 1: Parse all PDFs into structured JSON. Returns True on success."""
    print("\n" + "=" * 60)
    print("STEP 1: Parsing PDFs")
    print("=" * 60)

    t0 = time.time()
    ok = True

    print(f"\n[1/3] Parsing Companies Act, 2013...")
    act_path = DATA_DIR / COMPANIES_ACT_PDF
    if not act_path.exists():
        print(f"  ERROR: {act_path} not found. Place PDFs in {DATA_DIR}")
        ok = False
    else:
        act = parse_companies_act(act_path)
        out = PARSED_DIR / "companies_act_2013.json"
        save_parsed_act(act, out)
        total_sections = sum(len(ch.sections) for ch in act.chapters)
        print(f"  -> {len(act.chapters)} chapters, {total_sections} sections")

    print(f"\n[2/3] Parsing Corporate Laws (Amendment) Act, 2026...")
    amend_path = DATA_DIR / AMENDMENT_ACT_PDF
    if not amend_path.exists():
        print(f"  ERROR: {amend_path} not found.")
        ok = False
    else:
        amend = parse_amendment_act(amend_path)
        out = PARSED_DIR / "amendment_act_2026.json"
        save_parsed_amendments(amend, out)
        typed = {}
        for d in amend.directives:
            typed[d.amendment_type] = typed.get(d.amendment_type, 0) + 1
        print(f"  -> {len(amend.directives)} directives: {typed}")

    print(f"\n[3/3] Parsing Companies Rules, 2014...")
    rules_path = DATA_DIR / COMPANIES_RULES_PDF
    if not rules_path.exists():
        print(f"  ERROR: {rules_path} not found.")
        ok = False
    else:
        rules = parse_companies_rules(rules_path)
        out = PARSED_DIR / "companies_rules_2014.json"
        save_parsed_rules(rules, out)
        with_text = sum(1 for r in rules.rules if r.text)
        print(f"  -> {len(rules.rules)} rules ({with_text} with extracted text)")

    print(f"\nParsing complete in {time.time() - t0:.1f}s")
    return ok


def step_load() -> bool:
    """Steps 2-4: Load into Neo4j, apply amendments, verify. Returns True on success."""
    print("\n" + "=" * 60)
    print("STEP 2: Creating Neo4j Schema")
    print("=" * 60)

    driver = get_driver()
    try:
        create_schema(driver)

        print("\n" + "=" * 60)
        print("STEP 3: Loading Data into Neo4j")
        print("=" * 60)
        clear_graph(driver)
        t0 = time.time()
        load_all(driver)
        print(f"Loading complete in {time.time() - t0:.1f}s")

        print("\n" + "=" * 60)
        print("STEP 4: Applying Amendments")
        print("=" * 60)
        stats = apply_amendments(driver)
        for k, v in stats.items():
            print(f"  {k:30s} : {v}")

        print("\n" + "=" * 60)
        print("STEP 5: Verification")
        print("=" * 60)
        counts = verify_graph(driver)
        for label, count in counts.items():
            print(f"  {label:20s} : {count}")

        print("\nIngestion pipeline complete!")
        return True
    except Exception as e:
        print(f"\nERROR during ingestion: {e}", file=sys.stderr)
        return False
    finally:
        driver.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Legal Knowledge Graph ingestion pipeline")
    parser.add_argument("--parse-only", action="store_true", help="Only parse PDFs (no Neo4j)")
    parser.add_argument("--load-only", action="store_true", help="Only load into Neo4j (skip parsing)")
    args = parser.parse_args()

    if args.parse_only:
        return 0 if step_parse() else 1
    elif args.load_only:
        return 0 if step_load() else 1
    else:
        if not step_parse():
            return 1
        return 0 if step_load() else 1


if __name__ == "__main__":
    sys.exit(main())
