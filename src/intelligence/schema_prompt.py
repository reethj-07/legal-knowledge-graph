"""
Graph schema context and few-shot examples for the LLM intelligence layer.
"""

GRAPH_SCHEMA = """
## Neo4j Graph Schema — Legal Knowledge Graph

### Node Labels
- Act          {name, year, full_title}
- Chapter      {uid, number, roman, title}
- Section      {uid, number, title, original_text, current_text, is_omitted, is_inserted, chapter_num}
- SubSection   {uid, number, text, parent_section}
- Proviso      {uid, text, order_num}
- Explanation  {uid, text}
- Amendment    {uid, type, description, amendment_section, old_text, new_text}
              type ∈ {SUBSTITUTION, INSERTION, DELETION, OMISSION, NEW_SECTION}
- AmendmentAct {name, year, full_title}
- Rule         {uid, number, title, text, source_section}
- RuleSet      {name, year}
- Definition   {uid, term, meaning}

### Relationships
- (Act)-[:CONTAINS_CHAPTER]->(Chapter)
- (Chapter)-[:CONTAINS_SECTION]->(Section)
- (Section)-[:HAS_SUBSECTION]->(SubSection)
- (Section)-[:HAS_PROVISO]->(Proviso)
- (Section)-[:HAS_EXPLANATION]->(Explanation)
- (Section)-[:AMENDED_BY]->(Amendment)        # generic: any amendment
- (Section)-[:SUBSTITUTES]->(Amendment)        # typed: word/phrase substitution
- (Section)-[:INSERTS]->(Amendment)            # typed: new content insertion
- (Section)-[:DELETES]->(Amendment)            # typed: content deletion/omission
- (Amendment)-[:DEFINED_IN]->(AmendmentAct)
- (Section)-[:REFERS_TO]->(Section)            # cross-references between provisions
- (Section)-[:GOVERNED_BY_RULE]->(Rule)
- (Rule)-[:DERIVED_RULE]->(Section)            # rule is derived from this section
- (RuleSet)-[:CONTAINS_RULE]->(Rule)

### Important Notes
- Section.number is a string (e.g. "2", "3A", "10A", "378Z")
- Use s.number = $value for exact lookups, toLower() + CONTAINS for text search
- The Act is "Companies Act" with year 2013
- The AmendmentAct is "Corporate Laws (Amendment) Act" with year 2026
- The RuleSet is "Companies (Incorporation) Rules" with year 2014
- AMENDED_BY is the generic amendment relationship; SUBSTITUTES/INSERTS/DELETES are typed variants
"""

FEW_SHOT_EXAMPLES = [
    {
        "question": "What is the current version of section 135?",
        "cypher": (
            "MATCH (a:Act)-[:CONTAINS_CHAPTER]->(c:Chapter)"
            "-[:CONTAINS_SECTION]->(s:Section {number: '135'})\n"
            "RETURN s.number AS section, s.title AS title, "
            "s.current_text AS current_text, c.title AS chapter"
        ),
    },
    {
        "question": "What amendments have been made to section 132?",
        "cypher": (
            "MATCH (s:Section {number: '132'})-[:AMENDED_BY]->(am:Amendment)"
            "-[:DEFINED_IN]->(aa:AmendmentAct)\n"
            "RETURN am.type AS type, am.description AS description, "
            "am.old_text AS old_text, am.new_text AS new_text, "
            "aa.name AS act, aa.year AS year"
        ),
    },
    {
        "question": "Which rules apply to section 7?",
        "cypher": (
            "MATCH (s:Section {number: '7'})-[:GOVERNED_BY_RULE]->(r:Rule)"
            "<-[:CONTAINS_RULE]-(rs:RuleSet)\n"
            "RETURN r.number AS rule, r.title AS title, "
            "r.text AS text, rs.name AS ruleset"
        ),
    },
    {
        "question": "Show me all sections about directors",
        "cypher": (
            "MATCH (s:Section)\n"
            "WHERE toLower(s.title) CONTAINS 'director'\n"
            "RETURN s.number AS section, s.title AS title\n"
            "ORDER BY s.number LIMIT 25"
        ),
    },
    {
        "question": "What sections does section 139 refer to?",
        "cypher": (
            "MATCH (s:Section {number: '139'})-[:REFERS_TO]->(ref:Section)\n"
            "RETURN ref.number AS referenced_section, ref.title AS title"
        ),
    },
    {
        "question": "Which sections have had text substituted by the amendment act?",
        "cypher": (
            "MATCH (s:Section)-[:SUBSTITUTES]->(am:Amendment)\n"
            "WHERE am.old_text <> ''\n"
            "RETURN s.number AS section, s.title AS title, "
            "am.old_text AS old_text, am.new_text AS new_text\n"
            "LIMIT 25"
        ),
    },
    {
        "question": "How many sections are in the Act?",
        "cypher": "MATCH (s:Section) RETURN count(s) AS total_sections",
    },
    {
        "question": "List all chapters in the Companies Act",
        "cypher": (
            "MATCH (a:Act {name: 'Companies Act'})-[:CONTAINS_CHAPTER]->(c:Chapter)\n"
            "RETURN c.roman AS roman, c.title AS title, c.number AS number\n"
            "ORDER BY c.number"
        ),
    },
    {
        "question": "What is the original vs current text of section 68?",
        "cypher": (
            "MATCH (s:Section {number: '68'})\n"
            "RETURN s.number AS section, s.title AS title, "
            "s.original_text AS original, s.current_text AS current"
        ),
    },
    {
        "question": "Which sections have had new content inserted by amendments?",
        "cypher": (
            "MATCH (s:Section)-[:INSERTS]->(am:Amendment)-[:DEFINED_IN]->(aa:AmendmentAct)\n"
            "RETURN s.number AS section, s.title AS title, "
            "am.description AS description, aa.name AS act"
        ),
    },
]


def build_system_prompt() -> str:
    """Assemble the full system prompt for Text-to-Cypher generation."""
    examples_text = ""
    for i, ex in enumerate(FEW_SHOT_EXAMPLES, 1):
        examples_text += (
            f"\nExample {i}:\n"
            f"  Q: {ex['question']}\n"
            f"  Cypher:\n    {ex['cypher']}\n"
        )

    return f"""You are an expert Cypher query generator for a Neo4j Legal Knowledge Graph.

{GRAPH_SCHEMA}

## Task
Given a natural-language question about Indian corporate law, generate a single
Cypher query that answers it using the schema above.

## Rules
1. Output ONLY the Cypher query — no explanation, no markdown fences.
2. Use parameterised values where appropriate ($section_number, $keyword, etc.).
3. For section lookups use: Section {{number: $section_number}}
4. Always RETURN meaningful column aliases.
5. For text search use: toLower(s.title) CONTAINS toLower($keyword)
6. Limit results to 25 unless the user asks for more.
7. For amendment-type queries, prefer typed relationships (SUBSTITUTES/INSERTS/DELETES) over filtering on am.type.

## Examples
{examples_text}
"""
