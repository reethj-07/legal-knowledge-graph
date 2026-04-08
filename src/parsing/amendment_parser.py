"""
Parse the Corporate Laws (Amendment) Act, 2026 PDF.

Focuses on Chapter III which amends the Companies Act, 2013.
Extracts each amendment directive: substitutions, insertions, deletions,
and maps them to target sections in the Companies Act.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pdfplumber

log = logging.getLogger(__name__)

_PAGE_MARKER_RE = re.compile(r"^--\s*\d+\s+of\s+\d+\s*--$", re.MULTILINE)

# Marginal notes sit on the right side of the gazette; they are short
# annotation lines like "Amendment of\nsection 2." or "Insertion of new\nsection 12A."
_MARGINAL_RE = re.compile(
    r"^(?:Amendment of|Insertion of new|Substitution of new|"
    r"Short title and|Share capital of|Certain class|Power of|"
    r"Fund of|Civil courts|Protection of|Transparency in)\n"
    r"[^\n]{3,60}\n?",
    re.MULTILINE,
)

# Line numbers that appear in the margin of the Bill
_LINE_NUMBER_RE = re.compile(r"^\d{1,2}\s*$", re.MULTILINE)


@dataclass
class AmendmentDirective:
    amendment_section: str
    target_section: str
    amendment_type: str   # SUBSTITUTION | INSERTION | DELETION | OMISSION | NEW_SECTION
    description: str
    old_text: str = ""
    new_text: str = ""
    target_subsection: str = ""
    target_clause: str = ""


@dataclass
class ParsedAmendmentAct:
    name: str
    year: int
    full_title: str
    directives: list[AmendmentDirective] = field(default_factory=list)


def _extract_text(pdf_path: Path) -> str:
    pages: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages.append(text)
    return "\n".join(pages)


def _clean_text(raw: str) -> str:
    text = _PAGE_MARKER_RE.sub("", raw)
    text = _LINE_NUMBER_RE.sub("", text)
    text = _MARGINAL_RE.sub("", text)
    # Remove Act reference numbers (e.g. "18 of 2013." on their own line)
    text = re.sub(r"^\d+ of \d{4}\.\s*$", "", text, flags=re.MULTILINE)
    # Remove "50 of 2019." style citation lines
    text = re.sub(r"^\d+ of \d{4}\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def _find_chapter_iii(text: str) -> str:
    """Extract only Chapter III: Amendments to the Companies Act, 2013."""
    start = re.search(
        r"CHAPTER\s+III\s*\n\s*AMENDMENTS\s+TO\s+THE\s+COMPANIES\s+ACT",
        text,
    )
    if not start:
        start = re.search(r"CHAPTER\s+III", text)
    if not start:
        return text

    end = re.search(r"CHAPTER\s+IV", text[start.end():])
    if end:
        return text[start.start():start.end() + end.start()]
    return text[start.start():]


def _split_amendment_sections(chapter_text: str) -> list[tuple[str, str]]:
    """Split Chapter III into per-section amendment blocks."""
    pattern = re.compile(r"^(\d+)\.\s+(?:In|After|For)\s+", re.MULTILINE)
    positions = [(m.start(), m.group(1)) for m in pattern.finditer(chapter_text)]

    blocks: list[tuple[str, str]] = []
    for i, (pos, num) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else len(chapter_text)
        blocks.append((num, chapter_text[pos:end].strip()))
    return blocks


def _detect_target_section(block: str) -> str:
    """Detect which section of the Companies Act is being amended."""
    m = re.search(
        r"(?:In|After|For)\s+section\s+(\d+[A-Z]?)\s+of\s+the\s+principal\s+Act",
        block, re.IGNORECASE,
    )
    if m:
        return m.group(1)
    m2 = re.search(
        r"section\s+(\d+[A-Z]?)\s+of\s+the\s+principal\s+Act",
        block, re.IGNORECASE,
    )
    return m2.group(1) if m2 else ""


def _classify_amendment(block: str) -> list[AmendmentDirective]:
    """Classify all amendment directives within a single amendment section."""
    directives: list[AmendmentDirective] = []
    sec_match = re.match(r"^(\d+)\.\s+", block)
    amend_sec = sec_match.group(1) if sec_match else ""
    target = _detect_target_section(block)

    if not target:
        return directives

    # --- 1. Quoted substitutions: for the words "X", the words "Y" shall be substituted ---
    for m in re.finditer(
        r'for\s+the\s+words?\s+["\u201c]([^"\u201d]+)["\u201d]'
        r'[^"\u201c]*?'
        r'the\s+words?\s+["\u201c]([^"\u201d]+)["\u201d]\s+shall\s+be\s+substituted',
        block, re.IGNORECASE | re.DOTALL,
    ):
        directives.append(AmendmentDirective(
            amendment_section=amend_sec,
            target_section=target,
            amendment_type="SUBSTITUTION",
            description=f'In section {target}: replace "{m.group(1)[:80]}" with "{m.group(2)[:80]}"',
            old_text=m.group(1),
            new_text=m.group(2),
        ))

    # --- 2. Unquoted substitutions: for the word "X", the word "Y" shall be substituted ---
    for m in re.finditer(
        r'for\s+the\s+word\s+["\u201c]([^"\u201d]+)["\u201d]'
        r'[^"\u201c]*?'
        r'the\s+word\s+["\u201c]([^"\u201d]+)["\u201d]\s+shall\s+be\s+substituted',
        block, re.IGNORECASE | re.DOTALL,
    ):
        if not any(d.old_text == m.group(1) for d in directives):
            directives.append(AmendmentDirective(
                amendment_section=amend_sec,
                target_section=target,
                amendment_type="SUBSTITUTION",
                description=f'In section {target}: replace "{m.group(1)[:80]}" with "{m.group(2)[:80]}"',
                old_text=m.group(1),
                new_text=m.group(2),
            ))

    # --- 3. Insertions with "the following ... shall be inserted" ---
    for m in re.finditer(
        r"(?:after\s+(?:sub-section|clause|section|proviso|the\s+words?)\s*"
        r"\(?([^),]{1,60})\)?,?\s*)?"
        r"the\s+following\s+(sub-section|section|clause|proviso|provisos?|"
        r"sub-sections|clauses|words|Explanation)\s+shall\s+be\s+inserted",
        block, re.IGNORECASE,
    ):
        after_target = (m.group(1) or "").strip()
        element_type = m.group(2).strip()
        directives.append(AmendmentDirective(
            amendment_section=amend_sec,
            target_section=target,
            amendment_type="INSERTION",
            description=f"In section {target}: insert new {element_type} after {after_target}".rstrip(),
            target_subsection=after_target,
        ))

    # --- 4. Omissions: "shall be omitted" ---
    for m in re.finditer(
        r'the\s+words?\s+["\u201c]([^"\u201d]+)["\u201d]\s+shall\s+be\s+omitted',
        block, re.IGNORECASE,
    ):
        directives.append(AmendmentDirective(
            amendment_section=amend_sec,
            target_section=target,
            amendment_type="OMISSION",
            description=f'In section {target}: omit "{m.group(1)[:80]}"',
            old_text=m.group(1),
        ))

    # --- 5. New section: "After section X ... the following section shall be inserted" ---
    if re.search(
        r"After\s+section\s+\d+[A-Z]?\s+of\s+the\s+principal\s+Act",
        block, re.IGNORECASE,
    ):
        new_sec = re.search(r'["\u201c](\d+[A-Z]?)\.\s*\(1\)', block)
        if new_sec:
            if not any(d.amendment_type == "NEW_SECTION" and d.target_section == new_sec.group(1)
                       for d in directives):
                directives.append(AmendmentDirective(
                    amendment_section=amend_sec,
                    target_section=new_sec.group(1),
                    amendment_type="NEW_SECTION",
                    description=f"Insert new section {new_sec.group(1)} after section {target}",
                ))

    # --- 6. Substitution of entire sub-section/proviso ---
    for m in re.finditer(
        r"for\s+(?:sub-section|clause|the\s+proviso|the\s+Explanation)\s*"
        r"\(?([^)]{1,30})\)?,?\s*"
        r"the\s+following\s+(?:sub-section|clause|proviso|Explanation)\s+shall\s+be\s+substituted",
        block, re.IGNORECASE,
    ):
        element = (m.group(1) or "").strip()
        directives.append(AmendmentDirective(
            amendment_section=amend_sec,
            target_section=target,
            amendment_type="SUBSTITUTION",
            description=f"In section {target}: substitute {element} with new text",
            target_subsection=element,
        ))

    # Fallback: if nothing was extracted, record the block as a complex amendment
    if not directives:
        desc_preview = block[:200].replace("\n", " ").strip()
        directives.append(AmendmentDirective(
            amendment_section=amend_sec,
            target_section=target,
            amendment_type="SUBSTITUTION",
            description=f"Complex amendment to section {target}: {desc_preview}",
        ))

    return directives


def parse_amendment_act(pdf_path: Path) -> ParsedAmendmentAct:
    """Main entry point: parse the Amendment Act PDF."""
    raw = _extract_text(pdf_path)
    text = _clean_text(raw)
    chapter_iii = _find_chapter_iii(text)
    blocks = _split_amendment_sections(chapter_iii)

    act = ParsedAmendmentAct(
        name="Corporate Laws (Amendment) Act",
        year=2026,
        full_title="The Corporate Laws (Amendment) Act, 2026 (Bill No. 85 of 2026)",
    )

    for sec_num, block_text in blocks:
        directives = _classify_amendment(block_text)
        act.directives.extend(directives)

    log.info("Parsed %d amendment directives from %d blocks", len(act.directives), len(blocks))
    return act


def save_parsed_amendments(act: ParsedAmendmentAct, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(asdict(act), f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    from src.config import DATA_DIR, PARSED_DIR, AMENDMENT_ACT_PDF

    act = parse_amendment_act(DATA_DIR / AMENDMENT_ACT_PDF)
    out = PARSED_DIR / "amendment_act_2026.json"
    save_parsed_amendments(act, out)
    typed = {}
    for d in act.directives:
        typed[d.amendment_type] = typed.get(d.amendment_type, 0) + 1
    print(f"Parsed {len(act.directives)} amendment directives -> {out}")
    print(f"  Types: {typed}")
    with_text = sum(1 for d in act.directives if d.old_text or d.new_text)
    print(f"  With extracted text: {with_text}/{len(act.directives)}")
