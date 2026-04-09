"""
Pre-built Cypher query templates for the Legal Knowledge Graph.

Every template is a parameterised Cypher string keyed by name.
11 templates cover section lookup, amendments (generic + typed), rules,
full context, search, chapter listing, stats, and cross-reference chains.
"""

# Q1 — Current effective version of a given section
CURRENT_VERSION = """
MATCH (a:Act)-[:CONTAINS_CHAPTER]->(c:Chapter)-[:CONTAINS_SECTION]->(s:Section)
WHERE s.number = $section_number
RETURN s.number      AS section_number,
       s.title       AS title,
       s.current_text AS current_text,
       s.original_text AS original_text,
       s.is_omitted  AS is_omitted,
       s.is_inserted AS is_inserted,
       c.roman       AS chapter_roman,
       c.title       AS chapter_title,
       a.name        AS act_name
"""

# Q2 — All amendments affecting a specific provision
AMENDMENTS_FOR_SECTION = """
MATCH (s:Section)-[:AMENDED_BY]->(am:Amendment)-[:DEFINED_IN]->(aa:AmendmentAct)
WHERE s.number = $section_number
RETURN am.type              AS amendment_type,
       am.description       AS description,
       am.old_text          AS old_text,
       am.new_text          AS new_text,
       am.amendment_section AS amendment_section,
       aa.name              AS amendment_act,
       aa.year              AS amendment_year
ORDER BY aa.year
"""

# Q3 — Rules applicable under a given section
RULES_FOR_SECTION = """
MATCH (s:Section)-[:GOVERNED_BY_RULE]->(r:Rule)<-[:CONTAINS_RULE]-(rs:RuleSet)
WHERE s.number = $section_number
RETURN r.number         AS rule_number,
       r.title          AS rule_title,
       r.text           AS rule_text,
       r.source_section AS source_section,
       rs.name          AS ruleset_name,
       rs.year          AS ruleset_year
ORDER BY r.number
"""

# Q4 — Structured explanation with full context
SECTION_FULL_CONTEXT = """
MATCH (a:Act)-[:CONTAINS_CHAPTER]->(c:Chapter)-[:CONTAINS_SECTION]->(s:Section)
WHERE s.number = $section_number
OPTIONAL MATCH (s)-[:HAS_SUBSECTION]->(ss:SubSection)
OPTIONAL MATCH (s)-[:AMENDED_BY]->(am:Amendment)-[:DEFINED_IN]->(aa:AmendmentAct)
OPTIONAL MATCH (s)-[:GOVERNED_BY_RULE]->(r:Rule)<-[:CONTAINS_RULE]-(rs:RuleSet)
OPTIONAL MATCH (s)-[:REFERS_TO]->(ref:Section)
OPTIONAL MATCH (s)-[:HAS_PROVISO]->(prov:Proviso)
OPTIONAL MATCH (s)-[:HAS_EXPLANATION]->(expl:Explanation)
RETURN s.number        AS section_number,
       s.title         AS title,
       s.current_text  AS current_text,
       s.original_text AS original_text,
       s.is_omitted    AS is_omitted,
       c.roman         AS chapter_roman,
       c.title         AS chapter_title,
       a.name          AS act_name,
       collect(DISTINCT {number: ss.number, text: ss.text}) AS subsections,
       collect(DISTINCT {type: am.type, description: am.description,
                         old_text: am.old_text, new_text: am.new_text,
                         act: aa.name, year: aa.year})       AS amendments,
       collect(DISTINCT {number: r.number, title: r.title,
                         ruleset: rs.name})                  AS rules,
       collect(DISTINCT {number: ref.number, title: ref.title}) AS cross_references,
       collect(DISTINCT prov.text)  AS provisos,
       collect(DISTINCT expl.text)  AS explanations
"""

# Q5 — Search sections by keyword in title or text
SEARCH_SECTIONS = """
MATCH (s:Section)
WHERE toLower(s.title) CONTAINS toLower($keyword)
   OR toLower(s.current_text) CONTAINS toLower($keyword)
RETURN s.number AS section_number,
       s.title  AS title,
       s.current_text AS text_preview
LIMIT 20
"""

# Q6 — All sections in a given chapter
SECTIONS_IN_CHAPTER = """
MATCH (c:Chapter)-[:CONTAINS_SECTION]->(s:Section)
WHERE c.roman = $chapter_roman OR c.number = $chapter_number
RETURN s.number AS section_number,
       s.title  AS title,
       s.is_omitted AS is_omitted
ORDER BY s.number
"""

# Q7 — Graph statistics
GRAPH_STATS = """
MATCH (a:Act) WITH count(a) AS acts
MATCH (c:Chapter) WITH acts, count(c) AS chapters
MATCH (s:Section) WITH acts, chapters, count(s) AS sections
MATCH (am:Amendment) WITH acts, chapters, sections, count(am) AS amendments
MATCH (r:Rule) WITH acts, chapters, sections, amendments, count(r) AS rules
RETURN acts, chapters, sections, amendments, rules
"""

# Q8 — Substitutions with before/after text diff
SUBSTITUTIONS_WITH_DIFF = """
MATCH (s:Section)-[:SUBSTITUTES]->(am:Amendment)-[:DEFINED_IN]->(aa:AmendmentAct)
WHERE am.old_text <> ''
RETURN s.number AS section_number,
       s.title  AS title,
       am.old_text AS old_text,
       am.new_text AS new_text,
       am.description AS description,
       aa.name AS amendment_act
ORDER BY s.number
"""

# Q9 — Insertions: new content added by amendments (optional section filter)
INSERTIONS = """
MATCH (s:Section)-[:INSERTS]->(am:Amendment)-[:DEFINED_IN]->(aa:AmendmentAct)
WHERE $section_number IS NULL OR s.number = $section_number
RETURN s.number AS section_number,
       s.title  AS title,
       am.description AS description,
       am.new_text AS new_text,
       aa.name AS amendment_act
ORDER BY s.number
"""

# Q10 — Deletions/omissions (optional section filter)
DELETIONS = """
MATCH (s:Section)-[:DELETES]->(am:Amendment)-[:DEFINED_IN]->(aa:AmendmentAct)
WHERE $section_number IS NULL OR s.number = $section_number
RETURN s.number AS section_number,
       s.title  AS title,
       am.old_text AS deleted_text,
       am.description AS description,
       aa.name AS amendment_act
ORDER BY s.number
"""

# Q11 — Multi-hop cross-reference traversal
CROSS_REFERENCE_CHAIN = """
MATCH path = (s:Section {number: $section_number})-[:REFERS_TO*1..2]->(ref:Section)
RETURN [n IN nodes(path) | n.number + ': ' + n.title] AS chain,
       length(path) AS hops
ORDER BY hops
"""

TEMPLATES = {
    "current_version": CURRENT_VERSION,
    "amendments_for_section": AMENDMENTS_FOR_SECTION,
    "rules_for_section": RULES_FOR_SECTION,
    "section_full_context": SECTION_FULL_CONTEXT,
    "search_sections": SEARCH_SECTIONS,
    "sections_in_chapter": SECTIONS_IN_CHAPTER,
    "graph_stats": GRAPH_STATS,
    "substitutions_with_diff": SUBSTITUTIONS_WITH_DIFF,
    "insertions": INSERTIONS,
    "deletions": DELETIONS,
    "cross_reference_chain": CROSS_REFERENCE_CHAIN,
}
