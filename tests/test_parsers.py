"""
Tests for PDF parser output quality.

Validates that parsed JSON files contain the expected structure and counts.
These tests run against the pre-generated JSON in data/parsed/ (no PDFs needed).
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PARSED_DIR = Path(__file__).resolve().parent.parent / "data" / "parsed"


@pytest.fixture
def act_data():
    path = PARSED_DIR / "companies_act_2013.json"
    if not path.exists():
        pytest.skip("Parsed JSON not found — run `python scripts/ingest.py --parse-only` first")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def amendment_data():
    path = PARSED_DIR / "amendment_act_2026.json"
    if not path.exists():
        pytest.skip("Parsed JSON not found")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def rules_data():
    path = PARSED_DIR / "companies_rules_2014.json"
    if not path.exists():
        pytest.skip("Parsed JSON not found")
    return json.loads(path.read_text(encoding="utf-8"))


class TestActParser:
    def test_has_chapters(self, act_data):
        assert len(act_data["chapters"]) >= 25, "Act should have at least 25 chapters"

    def test_has_sections(self, act_data):
        total = sum(len(ch["sections"]) for ch in act_data["chapters"])
        assert total >= 300, f"Act should have at least 300 sections, got {total}"

    def test_section_has_required_fields(self, act_data):
        sec = act_data["chapters"][0]["sections"][0]
        for field in ("number", "title", "full_text", "is_omitted", "subsections"):
            assert field in sec, f"Section missing field: {field}"

    def test_limited_duplicate_section_numbers(self, act_data):
        """Some duplicates may exist due to PDF parsing artifacts, but should be minimal."""
        all_numbers = []
        for ch in act_data["chapters"]:
            for sec in ch["sections"]:
                all_numbers.append(sec["number"])
        duplicate_ratio = 1 - (len(set(all_numbers)) / len(all_numbers))
        assert duplicate_ratio < 0.1, f"Too many duplicates: {duplicate_ratio:.1%}"

    def test_chapter_has_roman_numeral(self, act_data):
        for ch in act_data["chapters"]:
            assert ch["roman"], f"Chapter {ch['number']} missing roman numeral"

    def test_section_1_exists(self, act_data):
        all_sections = [s for ch in act_data["chapters"] for s in ch["sections"]]
        sec1 = [s for s in all_sections if s["number"] == "1"]
        assert len(sec1) >= 1, "Section 1 should exist"

    def test_cross_references_are_strings(self, act_data):
        for ch in act_data["chapters"]:
            for sec in ch["sections"]:
                for ref in sec.get("cross_references", []):
                    assert isinstance(ref, str), f"Cross-ref should be string, got {type(ref)}"


class TestAmendmentParser:
    def test_has_directives(self, amendment_data):
        assert len(amendment_data["directives"]) >= 50, "Should have at least 50 directives"

    def test_directive_has_required_fields(self, amendment_data):
        d = amendment_data["directives"][0]
        for field in ("amendment_section", "target_section", "amendment_type", "description"):
            assert field in d, f"Directive missing field: {field}"

    def test_valid_amendment_types(self, amendment_data):
        valid = {"SUBSTITUTION", "INSERTION", "DELETION", "OMISSION", "NEW_SECTION"}
        for d in amendment_data["directives"]:
            assert d["amendment_type"] in valid, f"Invalid type: {d['amendment_type']}"

    def test_some_have_extracted_text(self, amendment_data):
        with_text = sum(1 for d in amendment_data["directives"]
                        if d.get("old_text") or d.get("new_text"))
        assert with_text >= 10, f"Expected at least 10 directives with text, got {with_text}"

    def test_substitutions_exist(self, amendment_data):
        subs = [d for d in amendment_data["directives"] if d["amendment_type"] == "SUBSTITUTION"]
        assert len(subs) >= 30, f"Expected at least 30 substitutions, got {len(subs)}"


class TestRulesParser:
    def test_has_rules(self, rules_data):
        assert len(rules_data["rules"]) == 20

    def test_rule_has_required_fields(self, rules_data):
        r = rules_data["rules"][0]
        for field in ("number", "title", "text", "source_section"):
            assert field in r, f"Rule missing field: {field}"

    def test_most_rules_have_text(self, rules_data):
        with_text = sum(1 for r in rules_data["rules"] if r["text"])
        assert with_text >= 10, f"Expected at least 10 rules with text, got {with_text}"

    def test_source_sections_are_valid(self, rules_data):
        for r in rules_data["rules"]:
            assert r["source_section"].isdigit(), f"Source section should be numeric: {r['source_section']}"
