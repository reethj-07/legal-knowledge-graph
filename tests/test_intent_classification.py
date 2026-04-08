"""
Tests for the intelligence layer's intent classification and template matching.

These tests verify the NL-to-Cypher pipeline without requiring Neo4j or OpenAI.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.intelligence.text_to_cypher import classify_intent, QueryIntent, _extract_section_number, _extract_keyword


class TestIntentClassification:
    """Test that natural language questions are classified correctly."""

    def test_section_lookup(self):
        intent, ent = classify_intent("What is the current version of section 135?")
        assert intent == QueryIntent.SECTION_LOOKUP
        assert ent["section_number"] == "135"

    def test_amendment_query(self):
        intent, ent = classify_intent("What amendments have been made to section 132?")
        assert intent == QueryIntent.AMENDMENT_QUERY
        assert ent["section_number"] == "132"

    def test_rule_query(self):
        intent, ent = classify_intent("Which rules apply to section 7?")
        assert intent == QueryIntent.RULE_QUERY
        assert ent["section_number"] == "7"

    def test_full_context(self):
        intent, ent = classify_intent("Explain section 2 in detail")
        assert intent == QueryIntent.FULL_CONTEXT
        assert ent["section_number"] == "2"

    def test_cross_reference(self):
        intent, ent = classify_intent("What sections does section 139 refer to?")
        assert intent == QueryIntent.CROSS_REFERENCE
        assert ent["section_number"] == "139"

    def test_amendment_diff(self):
        intent, ent = classify_intent("What text was substituted in section 68?")
        assert intent == QueryIntent.AMENDMENT_DIFF
        assert ent["section_number"] == "68"

    def test_statistics(self):
        intent, _ = classify_intent("How many sections are in the Act?")
        assert intent == QueryIntent.STATISTICS

    def test_keyword_search(self):
        intent, ent = classify_intent("Show me sections about directors")
        assert intent == QueryIntent.KEYWORD_SEARCH
        assert "keyword" in ent

    def test_general_fallback(self):
        intent, _ = classify_intent("Tell me something interesting")
        assert intent == QueryIntent.GENERAL

    def test_section_number_with_letter(self):
        intent, ent = classify_intent("What is section 12A about?")
        assert ent["section_number"] == "12A"

    def test_section_number_case_insensitive(self):
        _, ent = classify_intent("Show me SECTION 42")
        assert ent["section_number"] == "42"


class TestEntityExtraction:
    """Test entity extraction from user questions."""

    def test_extract_section_simple(self):
        assert _extract_section_number("What is section 42?") == "42"

    def test_extract_section_with_letter(self):
        assert _extract_section_number("section 12A of the Act") == "12A"

    def test_extract_section_none(self):
        assert _extract_section_number("Tell me about directors") is None

    def test_extract_keyword_about(self):
        assert _extract_keyword("sections about corporate social responsibility?") is not None

    def test_extract_keyword_related(self):
        kw = _extract_keyword("sections related to audit?")
        assert kw is not None
        assert "audit" in kw


class TestTemplateMatching:
    """Test that template matching produces correct Cypher for known intents."""

    def test_current_version_returns_cypher(self):
        from src.intelligence.text_to_cypher import _match_template
        result = _match_template(QueryIntent.SECTION_LOOKUP, {"section_number": "135"})
        assert result is not None
        name, params = result
        assert name == "current_version"
        assert params["section_number"] == "135"

    def test_amendments_returns_cypher(self):
        from src.intelligence.text_to_cypher import _match_template
        result = _match_template(QueryIntent.AMENDMENT_QUERY, {"section_number": "132"})
        assert result is not None
        name, params = result
        assert name == "amendments_for_section"

    def test_rules_returns_cypher(self):
        from src.intelligence.text_to_cypher import _match_template
        result = _match_template(QueryIntent.RULE_QUERY, {"section_number": "7"})
        assert result is not None
        assert result[0] == "rules_for_section"

    def test_stats_no_params_needed(self):
        from src.intelligence.text_to_cypher import _match_template
        result = _match_template(QueryIntent.STATISTICS, {})
        assert result is not None
        assert result[0] == "graph_stats"

    def test_search_needs_keyword(self):
        from src.intelligence.text_to_cypher import _match_template
        result = _match_template(QueryIntent.KEYWORD_SEARCH, {})
        assert result is None  # should fail without keyword

    def test_search_with_keyword(self):
        from src.intelligence.text_to_cypher import _match_template
        result = _match_template(QueryIntent.KEYWORD_SEARCH, {"keyword": "director"})
        assert result is not None
        assert result[0] == "search_sections"


class TestEndToEnd:
    """Test the full generate_cypher pipeline (without LLM/Neo4j)."""

    def test_full_pipeline_template_path(self):
        from src.intelligence.text_to_cypher import generate_cypher
        cypher, params, method = generate_cypher("What amendments affect section 135?")
        assert method == "template"
        assert "$section_number" in cypher or params.get("section_number") == "135"
        assert "AMENDED_BY" in cypher

    def test_full_pipeline_search_fallback(self):
        from src.intelligence.text_to_cypher import generate_cypher
        cypher, params, method = generate_cypher("Tell me something random about the Act")
        assert method in ("template", "fallback")

    def test_full_pipeline_stats(self):
        from src.intelligence.text_to_cypher import generate_cypher
        cypher, params, method = generate_cypher("How many sections are in the Act?")
        assert method == "template"
        assert "count" in cypher.lower()
