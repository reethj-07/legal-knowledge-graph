"""
Streamlit demo UI for the Legal Knowledge Graph.

Run:  streamlit run src/ui/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import streamlit as st

from src.graph.schema import get_driver
from src.queries.query_engine import (
    execute_raw_cypher,
    get_amendments,
    get_current_version,
    get_full_context,
    get_graph_stats,
    get_rules,
    search_sections,
)
from src.intelligence.text_to_cypher import generate_cypher, classify_intent, enrich_with_cross_references
from src.intelligence.response_generator import generate_response

st.set_page_config(page_title="Legal Knowledge Graph", page_icon="⚖️", layout="wide")


@st.cache_resource
def _driver():
    return get_driver()


driver = _driver()

st.title("⚖️ Legal Knowledge Graph")
st.caption("Companies Act 2013 · Amendment Act 2026 · Rules 2014")

tab_nl, tab_section, tab_search, tab_cypher, tab_stats = st.tabs(
    ["Ask a Question", "Section Lookup", "Search", "Raw Cypher", "Graph Stats"]
)

# ---------------------------------------------------------------------------
# Tab 1: Natural Language Query
# ---------------------------------------------------------------------------
with tab_nl:
    st.subheader("Ask a natural-language question")
    question = st.text_input(
        "Question",
        placeholder="e.g. What amendments have been made to section 135?",
        key="nl_q",
    )
    if st.button("Ask", key="nl_btn") and question:
        with st.spinner("Classifying intent..."):
            intent, entities = classify_intent(question)
        st.markdown(f"**Intent:** `{intent}` | **Entities:** `{entities}`")

        with st.spinner("Generating query..."):
            cypher, params, method = generate_cypher(question, driver)

        st.markdown(f"**Method:** `{method}`")
        with st.expander("Generated Cypher", expanded=False):
            st.code(cypher, language="cypher")
            if params:
                st.json(params)

        with st.spinner("Executing..."):
            try:
                results = execute_raw_cypher(driver, cypher, params)
            except Exception as e:
                st.error(f"Query failed: {e}")
                results = []

        # Multi-hop enrichment
        sec_num = entities.get("section_number")
        if sec_num and results:
            results = enrich_with_cross_references(driver, sec_num, results)

        if results:
            resp = generate_response(question, results, cypher, method)
            st.markdown("---")
            st.markdown(resp["answer"])
            if resp["sources"]:
                st.caption("Sources: " + ", ".join(resp["sources"]))
        else:
            st.info("No results found.")

# ---------------------------------------------------------------------------
# Tab 2: Section Lookup
# ---------------------------------------------------------------------------
with tab_section:
    st.subheader("Look up a section")
    sec_num = st.text_input("Section number", placeholder="e.g. 135", key="sec_num")
    if sec_num:
        col1, col2 = st.columns(2)

        with col1:
            st.markdown("#### Current Version")
            data = get_current_version(driver, sec_num)
            if data:
                st.markdown(f"**Section {data['section_number']}:** {data['title']}")
                st.markdown(f"*Chapter {data['chapter_roman']} — {data['chapter_title']}*")
                if data.get("is_omitted"):
                    st.warning("This section has been omitted.")
                st.text_area("Current text", data.get("current_text", ""), height=300, key="cur_text")
            else:
                st.warning("Section not found.")

        with col2:
            st.markdown("#### Amendments")
            amendments = get_amendments(driver, sec_num)
            if amendments:
                for am in amendments:
                    st.markdown(
                        f"- **{am['amendment_type']}** "
                        f"(*{am.get('amendment_act', '')} {am.get('amendment_year', '')}*): "
                        f"{am['description']}"
                    )
            else:
                st.info("No amendments found for this section.")

            st.markdown("#### Applicable Rules")
            rules = get_rules(driver, sec_num)
            if rules:
                for r in rules:
                    st.markdown(f"- **Rule {r['rule_number']}**: {r['rule_title']} [{r.get('ruleset_name', '')}]")
            else:
                st.info("No rules found for this section.")

# ---------------------------------------------------------------------------
# Tab 3: Search
# ---------------------------------------------------------------------------
with tab_search:
    st.subheader("Search sections")
    keyword = st.text_input("Keyword", placeholder="e.g. audit, director, dividend", key="kw")
    if keyword:
        results = search_sections(driver, keyword)
        if results:
            for r in results:
                with st.expander(f"Section {r['section_number']}: {r['title']}"):
                    st.text(r.get("text_preview", "")[:1000])
        else:
            st.info("No matching sections found.")

# ---------------------------------------------------------------------------
# Tab 4: Raw Cypher
# ---------------------------------------------------------------------------
with tab_cypher:
    st.subheader("Execute raw Cypher")
    cypher_input = st.text_area(
        "Cypher query",
        value="MATCH (s:Section) RETURN s.number, s.title LIMIT 10",
        height=120,
        key="cypher_input",
    )
    if st.button("Run", key="cypher_btn"):
        try:
            results = execute_raw_cypher(driver, cypher_input)
            st.dataframe(results)
        except Exception as e:
            st.error(f"Error: {e}")

# ---------------------------------------------------------------------------
# Tab 5: Stats
# ---------------------------------------------------------------------------
with tab_stats:
    st.subheader("Knowledge Graph Statistics")
    stats = get_graph_stats(driver)
    if stats:
        cols = st.columns(5)
        for i, (k, v) in enumerate(stats.items()):
            cols[i % 5].metric(k.title(), v)
    else:
        st.info("No data in the graph yet. Run the ingestion pipeline first.")
