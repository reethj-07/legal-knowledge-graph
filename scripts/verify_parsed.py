"""Quick verification of parsed JSON files."""

import json
import sys
from pathlib import Path

# Resolve relative to this script's location so it works from any cwd
PARSED_DIR = Path(__file__).resolve().parent.parent / "data" / "parsed"


def main() -> int:
    ok = True

    act_path = PARSED_DIR / "companies_act_2013.json"
    if act_path.exists():
        act = json.loads(act_path.read_text(encoding="utf-8"))
        print("=== Companies Act, 2013 ===")
        print(f"Chapters: {len(act['chapters'])}")
        total_sec = sum(len(ch["sections"]) for ch in act["chapters"])
        print(f"Total sections: {total_sec}")
        for ch in act["chapters"][:5]:
            print(f"  Ch {ch['roman']} ({ch['title']}): {len(ch['sections'])} sections")
            if ch["sections"]:
                s = ch["sections"][0]
                print(f"    First: Section {s['number']} - {s['title'][:60]}")
                print(f"    Subsections: {len(s['subsections'])}, Cross-refs: {s['cross_references'][:3]}")
    else:
        print(f"MISSING: {act_path}")
        ok = False

    amend_path = PARSED_DIR / "amendment_act_2026.json"
    if amend_path.exists():
        amend = json.loads(amend_path.read_text(encoding="utf-8"))
        print(f"\n=== Amendment Act, 2026 ===")
        print(f"Directives: {len(amend['directives'])}")
        with_text = sum(1 for d in amend["directives"] if d.get("old_text") or d.get("new_text"))
        print(f"Directives with extracted text: {with_text}")
        for d in amend["directives"][:8]:
            print(f"  [{d['amendment_type']}] Section {d['target_section']}: {d['description'][:70]}")
    else:
        print(f"MISSING: {amend_path}")
        ok = False

    rules_path = PARSED_DIR / "companies_rules_2014.json"
    if rules_path.exists():
        rules = json.loads(rules_path.read_text(encoding="utf-8"))
        print(f"\n=== Companies Rules, 2014 ===")
        print(f"Rules: {len(rules['rules'])}")
        with_text = sum(1 for r in rules["rules"] if r.get("text"))
        print(f"Rules with extracted text: {with_text}")
        for r in rules["rules"][:8]:
            print(f"  Rule {r['number']}: {r['title']} (from Section {r['source_section']})")
    else:
        print(f"MISSING: {rules_path}")
        ok = False

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
