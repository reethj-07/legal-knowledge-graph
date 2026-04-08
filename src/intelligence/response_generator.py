"""
Generate grounded, structured responses from graph query results.

Every claim in the output is traced back to specific graph nodes so
the response is explainable and verifiable.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from src.config import OPENAI_API_KEY, OPENAI_MODEL

log = logging.getLogger(__name__)

_client = None


def _get_client():
    global _client
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set")
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(api_key=OPENAI_API_KEY)
    return _client


_SYSTEM_PROMPT = """You are a legal analyst AI that generates precise, structured
answers about Indian corporate law based ONLY on data retrieved from a
knowledge graph. You must follow these rules:

1. **Grounded**: Only state facts present in the provided graph data.
   Do NOT hallucinate or add information not in the data.
2. **Cited**: Reference specific section numbers, rule numbers, and
   amendment details from the data.
3. **Structured**: Organise your response with clear headings:
   - **Answer**: Direct answer to the question (2-3 sentences)
   - **Legal Basis**: Section number(s) and relevant text
   - **Amendment History**: Any amendments and their effects (if applicable)
   - **Applicable Rules**: Related rules (if applicable)
   - **Cross-References**: Related sections (if applicable)
4. **Concise**: Be precise and avoid verbose legalese.
5. If the data is empty or the section is not found, say so clearly.
"""


def _extract_sources(graph_data: list[dict[str, Any]]) -> list[str]:
    """Build a de-duplicated list of source identifiers for traceability."""
    sources: set[str] = set()
    for row in graph_data:
        if "section_number" in row:
            sources.add(f"Section {row['section_number']}")
        if "rule_number" in row or "rule" in row:
            rn = row.get("rule_number") or row.get("rule", "")
            if rn:
                sources.add(f"Rule {rn}")
        if "amendment_type" in row or "type" in row:
            at = row.get("amendment_type") or row.get("type", "")
            if at:
                sources.add(f"Amendment ({at})")
    return sorted(sources)


def generate_response(
    question: str,
    graph_data: list[dict[str, Any]],
    cypher_query: str,
    query_method: str,
) -> dict[str, Any]:
    """Generate a grounded response from graph query results.

    Returns a dict with:
      - answer: the structured text response
      - sources: list of section/rule numbers referenced
      - cypher: the Cypher query used
      - method: how the Cypher was generated (llm/template/fallback)
    """
    if not graph_data:
        return {
            "answer": "No data found for the given query. The section may not exist in the knowledge graph.",
            "sources": [],
            "cypher": cypher_query,
            "method": query_method,
        }

    sources = _extract_sources(graph_data)

    if not OPENAI_API_KEY:
        return _format_without_llm(question, graph_data, cypher_query, query_method, sources)

    data_str = json.dumps(graph_data, default=str, ensure_ascii=False)
    if len(data_str) > 8000:
        data_str = data_str[:8000] + "\n... (truncated)"

    try:
        client = _get_client()
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            temperature=0,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Question: {question}\n\nGraph data (from Cypher query):\n{data_str}",
                },
            ],
        )
        answer = (resp.choices[0].message.content or "").strip()
    except Exception:
        log.exception("LLM response generation failed")
        answer = _format_without_llm(question, graph_data, cypher_query, query_method, sources)["answer"]

    return {
        "answer": answer,
        "sources": sources,
        "cypher": cypher_query,
        "method": query_method,
    }


def _format_without_llm(
    question: str,
    data: list[dict[str, Any]],
    cypher: str,
    method: str,
    sources: list[str],
) -> dict[str, Any]:
    """Produce a structured response without an LLM call."""
    lines = [f"## Query Results for: {question}\n"]

    for row in data:
        sec = row.get("section_number") or row.get("section")
        title = row.get("title", "")
        if sec:
            lines.append(f"### Section {sec}: {title}")

        if "current_text" in row and row["current_text"]:
            text = str(row["current_text"])[:1500]
            lines.append(f"**Current Text:**\n{text}\n")

        if "original_text" in row and row.get("original_text") != row.get("current_text"):
            ot = str(row["original_text"])[:500]
            lines.append(f"**Original Text (before amendments):**\n{ot}\n")

        # Amendments flat rows
        at = row.get("amendment_type") or row.get("type")
        if at:
            act_name = row.get("amendment_act") or row.get("act", "")
            year = row.get("amendment_year") or row.get("year", "")
            desc = row.get("description", "")
            lines.append(f"- **{at}** ({act_name} {year}): {desc}")

        # Rules flat rows
        rn = row.get("rule_number") or row.get("rule")
        if rn:
            rt = row.get("rule_title") or row.get("title", "")
            rs = row.get("ruleset_name") or row.get("ruleset", "")
            lines.append(f"- **Rule {rn}**: {rt} [{rs}]")

        # Handle aggregated fields from SECTION_FULL_CONTEXT
        for key in ("amendments", "rules", "cross_references", "subsections", "provisos", "explanations"):
            items = row.get(key)
            if not items or not isinstance(items, list):
                continue
            # Filter out null-filled dicts
            if isinstance(items[0], dict):
                items = [i for i in items if any(v for v in i.values() if v)]
            else:
                items = [i for i in items if i]
            if items:
                lines.append(f"\n**{key.replace('_', ' ').title()}:**")
                for item in items:
                    if isinstance(item, dict):
                        parts = [f"{k}: {v}" for k, v in item.items() if v]
                        lines.append(f"  - {', '.join(parts)}")
                    else:
                        lines.append(f"  - {str(item)[:200]}")

        # Text preview for search results
        if "text_preview" in row and not row.get("current_text"):
            lines.append(f"**Preview:** {str(row['text_preview'])[:300]}\n")

    answer = "\n".join(lines)
    return {
        "answer": answer,
        "sources": sources,
        "cypher": cypher,
        "method": method,
    }
