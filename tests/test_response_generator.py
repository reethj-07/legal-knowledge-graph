"""
Tests for the response generator (non-LLM path).

Verifies that structured responses are generated correctly from graph data
without requiring an OpenAI API key.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.intelligence.response_generator import generate_response, _extract_sources


class TestSourceExtraction:
    def test_section_source(self):
        data = [{"section_number": "135", "title": "CSR"}]
        sources = _extract_sources(data)
        assert "Section 135" in sources

    def test_rule_source(self):
        data = [{"rule_number": "12", "rule_title": "Application for incorporation"}]
        sources = _extract_sources(data)
        assert "Rule 12" in sources

    def test_amendment_source(self):
        data = [{"amendment_type": "SUBSTITUTION", "description": "test"}]
        sources = _extract_sources(data)
        assert "Amendment (SUBSTITUTION)" in sources

    def test_mixed_sources(self):
        data = [
            {"section_number": "7", "title": "Inc"},
            {"rule_number": "12"},
            {"amendment_type": "INSERTION"},
        ]
        sources = _extract_sources(data)
        assert len(sources) == 3

    def test_deduplication(self):
        data = [
            {"section_number": "7"},
            {"section_number": "7"},
        ]
        sources = _extract_sources(data)
        assert sources.count("Section 7") == 1


class TestResponseGeneration:
    def test_empty_data_returns_not_found(self):
        resp = generate_response("What is section 999?", [], "MATCH ...", "template")
        assert "No data found" in resp["answer"]
        assert resp["sources"] == []

    def test_non_empty_data_returns_answer(self):
        data = [{"section_number": "135", "title": "CSR", "current_text": "Every company..."}]
        resp = generate_response("What is section 135?", data, "MATCH ...", "template")
        assert resp["answer"]
        assert "Section 135" in resp["sources"]
        assert resp["method"] == "template"

    def test_response_includes_cypher(self):
        data = [{"section_number": "7"}]
        resp = generate_response("test", data, "MATCH (s:Section) RETURN s", "llm")
        assert resp["cypher"] == "MATCH (s:Section) RETURN s"
        assert resp["method"] == "llm"

    def test_amendment_data_formatted(self):
        data = [{
            "amendment_type": "SUBSTITUTION",
            "description": "Replace 'shares' with 'securities'",
            "amendment_act": "Corporate Laws (Amendment) Act",
            "amendment_year": 2026,
        }]
        resp = generate_response("What amendments?", data, "MATCH ...", "template")
        assert "SUBSTITUTION" in resp["answer"]
        assert "Amendment (SUBSTITUTION)" in resp["sources"]
