"""
Parse the Companies Act, 2013 PDF into structured sections.

Extracts chapters, sections, sub-sections, clauses, provisos, and
explanations from the Act's body text (skips the table of contents).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pdfplumber

log = logging.getLogger(__name__)


@dataclass
class Clause:
    identifier: str
    text: str


@dataclass
class SubSection:
    number: str
    text: str
    clauses: list[Clause] = field(default_factory=list)


@dataclass
class Section:
    number: str
    title: str
    full_text: str
    is_omitted: bool = False
    subsections: list[SubSection] = field(default_factory=list)
    provisos: list[str] = field(default_factory=list)
    explanations: list[str] = field(default_factory=list)
    cross_references: list[str] = field(default_factory=list)


@dataclass
class Chapter:
    number: str
    roman: str
    title: str
    sections: list[Section] = field(default_factory=list)


@dataclass
class ParsedAct:
    name: str
    year: int
    full_title: str
    chapters: list[Chapter] = field(default_factory=list)


_CHAPTER_RE = re.compile(
    r"^CHAPTER\s+([IVXLC]+(?:\s*[A-Z])?)\s*$", re.MULTILINE
)

# Match section starts: "42. Issue of shares on private placement basis.—"
# Requires the title to look like a legal section title (starts with uppercase)
_SECTION_START_RE = re.compile(
    r"^(\d+[A-Z]?(?:-[A-Z])?)\.?\s+([A-Z][A-Za-z',\s\(\)]+?)\.?\s*[—–-]\s*",
    re.MULTILINE,
)

_SUBSECTION_RE = re.compile(r"^\((\d+)\)\s+")
_CLAUSE_RE = re.compile(r"^\(([a-z]{1,3})\)\s+")

# Match "section 42", "section 42A", "sections 12 and 13", "section 378Z-I"
_CROSS_REF_RE = re.compile(
    r"sections?\s+(\d+[A-Z]?(?:-[A-Z])?)", re.IGNORECASE
)

_PAGE_MARKER_RE = re.compile(r"^--\s*\d+\s+of\s+\d+\s*--$", re.MULTILINE)

# Gazette notification lines, footnotes, and amendment marginal notes
_NOISE_RE = re.compile(
    r"(?:"
    r"^\d+\.\s+.*?vide\s+notification.*$|"   # commencement footnotes
    r"^S\.O\.\s+\d+.*$|"                      # gazette notification refs
    r"^\*+\.?\s*.*$|"                          # asterisk footnotes
    r"^\d+\[\s*$|"                             # stray bracket-number lines
    r"^The\s+\w+\s+(?:subs\.|ins\.|omitted|added)\s+by\s+Act\b.*$"  # amendment marginal notes
    r")",
    re.MULTILINE | re.IGNORECASE,
)


def _extract_text(pdf_path: Path) -> str:
    """Extract full text from all pages of a PDF."""
    pages: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages.append(text)
    return "\n".join(pages)


def _clean_text(raw: str) -> str:
    """Remove page markers, stray page numbers, and gazette noise."""
    text = _PAGE_MARKER_RE.sub("", raw)
    text = re.sub(r"^\d{1,3}\s*$", "", text, flags=re.MULTILINE)
    text = _NOISE_RE.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def _find_body_start(text: str) -> int:
    """Find the start of the Act body (after the table of contents)."""
    marker = re.search(
        r"THE COMPANIES ACT,\s*2013\s*\nACT NO\.\s*18 OF 2013", text
    )
    if marker:
        return marker.start()
    marker2 = re.search(r"CHAPTER\s+I\s*\nPRELIMINARY", text)
    return marker2.start() if marker2 else 0


def _split_into_chapter_blocks(body: str) -> list[tuple[str, str, str]]:
    """Split body text into (roman_numeral, title, content) triples."""
    chapter_positions: list[tuple[int, str]] = []
    for m in _CHAPTER_RE.finditer(body):
        chapter_positions.append((m.start(), m.group(1).strip()))

    blocks: list[tuple[str, str, str]] = []
    for i, (pos, roman) in enumerate(chapter_positions):
        end = (
            chapter_positions[i + 1][0]
            if i + 1 < len(chapter_positions)
            else len(body)
        )
        chunk = body[pos:end].strip()

        title_match = re.search(
            r"CHAPTER\s+" + re.escape(roman) + r"\s*\n(.+?)(?:\n|$)", chunk
        )
        title = title_match.group(1).strip() if title_match else ""
        content_start = title_match.end() if title_match else 0
        content = chunk[content_start:].strip()
        blocks.append((roman, title, content))
    return blocks


def _parse_section_text(number: str, raw_title: str, body: str) -> Section:
    """Parse a single section's body into sub-sections, clauses, etc."""
    is_omitted = "[Omitted" in body or "[Omitted" in raw_title
    title = re.sub(r"\[Omitted\.?\]\.?", "", raw_title).strip().rstrip(".")

    provisos: list[str] = []
    explanations: list[str] = []

    # Split provisos (only match standalone proviso clauses, not mid-sentence)
    proviso_parts = re.split(
        r"\n\s*Provided\s+(?:that|further|also)\s+",
        body,
        flags=re.IGNORECASE,
    )
    main_body = proviso_parts[0]
    for p in proviso_parts[1:]:
        ptext = p.strip().rstrip(":")
        if ptext and len(ptext) > 10:
            provisos.append(ptext)

    # Split explanations (require em-dash or standalone start)
    expl_parts = re.split(r"\nExplanation\.?\s*[—–-]\s*", main_body)
    main_body = expl_parts[0]
    for e in expl_parts[1:]:
        etext = e.strip()
        if etext and len(etext) > 10:
            explanations.append(etext)

    subsections: list[SubSection] = []
    sub_splits = re.split(r"(?=^\(\d+\)\s+)", main_body, flags=re.MULTILINE)
    preamble = sub_splits[0].strip()

    for part in sub_splits[1:]:
        m = _SUBSECTION_RE.match(part)
        if not m:
            continue
        sub_num = m.group(1)
        sub_text = part[m.end():].strip()

        clauses: list[Clause] = []
        clause_splits = re.split(
            r"(?=^\([a-z]{1,3}\)\s+)", sub_text, flags=re.MULTILINE
        )
        sub_main = clause_splits[0].strip()
        for c in clause_splits[1:]:
            cm = _CLAUSE_RE.match(c)
            if cm:
                clauses.append(Clause(
                    identifier=cm.group(1),
                    text=c[cm.end():].strip(),
                ))

        subsections.append(SubSection(
            number=sub_num,
            text=sub_main,
            clauses=clauses,
        ))

    # Use the full body (not preamble+body) for cross-refs to avoid inconsistency
    cross_refs = sorted({
        m.group(1)
        for m in _CROSS_REF_RE.finditer(body)
        if m.group(1) != number
    })

    return Section(
        number=number,
        title=title,
        full_text=body.strip(),
        is_omitted=is_omitted,
        subsections=subsections,
        provisos=provisos,
        explanations=explanations,
        cross_references=cross_refs,
    )


def _is_valid_section_title(title: str) -> bool:
    """Reject titles that are clearly amendment marginal notes or noise."""
    noise_patterns = [
        r"^The\s+\w+\s+(?:subs|ins|omitted|added)\b",
        r"^Ins\.\s+by\s+Act",
        r"^Subs?\.\s+by\s+Act",
        r"^See\s+",
        r"^Cl\.\s*\(",
        r"^W\.e\.f\.",
        r"^\d+\s+of\s+\d{4}",
    ]
    for pat in noise_patterns:
        if re.match(pat, title, re.IGNORECASE):
            return False
    if len(title) < 3:
        return False
    return True


def _extract_sections_from_block(content: str) -> list[Section]:
    """Extract all sections from a chapter block's content."""
    positions: list[tuple[int, str, str]] = []

    for m in _SECTION_START_RE.finditer(content):
        sec_num = m.group(1)
        sec_title = m.group(2).strip()
        if _is_valid_section_title(sec_title):
            positions.append((m.start(), sec_num, sec_title))

    # Also capture omitted sections
    for m in re.finditer(
        r"^(\d+[A-Z]?(?:-[A-Z])?)\.?\s+\[Omitted\.?\]\.?\s*$",
        content,
        re.MULTILINE,
    ):
        sec_num = m.group(1)
        if not any(p[1] == sec_num for p in positions):
            positions.append((m.start(), sec_num, "[Omitted]"))

    # Deduplicate by section number — keep the first occurrence
    seen: set[str] = set()
    deduped: list[tuple[int, str, str]] = []
    positions.sort(key=lambda x: x[0])
    for pos, sec_num, sec_title in positions:
        if sec_num not in seen:
            seen.add(sec_num)
            deduped.append((pos, sec_num, sec_title))
    positions = deduped

    sections: list[Section] = []
    for i, (pos, sec_num, sec_title) in enumerate(positions):
        end = (
            positions[i + 1][0]
            if i + 1 < len(positions)
            else len(content)
        )
        body = content[pos:end].strip()
        # Strip the section header line
        header_match = re.match(
            r"^\d+[A-Z]?(?:-[A-Z])?\.\s+.+?[—–-]\s*", body
        )
        if header_match:
            body = body[header_match.end():]
        sections.append(_parse_section_text(sec_num, sec_title, body))

    return sections


def _roman_to_int(s: str) -> int:
    """Convert a roman numeral string (possibly with letter suffix) to int."""
    roman_part = re.match(r"[IVXLC]+", s.strip())
    if not roman_part:
        return 0
    s = roman_part.group(0)
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    total = 0
    for i, ch in enumerate(s):
        v = vals.get(ch, 0)
        if i + 1 < len(s) and v < vals.get(s[i + 1], 0):
            total -= v
        else:
            total += v
    return total


def parse_companies_act(pdf_path: Path) -> ParsedAct:
    """Main entry point: parse the full Companies Act, 2013 PDF."""
    raw = _extract_text(pdf_path)
    text = _clean_text(raw)
    body_start = _find_body_start(text)
    body = text[body_start:]

    chapter_blocks = _split_into_chapter_blocks(body)

    act = ParsedAct(
        name="Companies Act",
        year=2013,
        full_title="The Companies Act, 2013 (Act No. 18 of 2013)",
    )

    for roman, title, content in chapter_blocks:
        sections = _extract_sections_from_block(content)
        num = str(_roman_to_int(roman))
        # Append letter suffix for chapters like XXIA
        suffix_match = re.search(r"[IVXLC]+\s*([A-Z])$", roman.strip())
        if suffix_match:
            num += suffix_match.group(1)
        chapter = Chapter(
            number=num,
            roman=roman,
            title=title,
            sections=sections,
        )
        act.chapters.append(chapter)

    return act


def save_parsed_act(act: ParsedAct, output_path: Path) -> None:
    """Serialize the parsed act to JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(asdict(act), f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    from src.config import DATA_DIR, PARSED_DIR, COMPANIES_ACT_PDF

    act = parse_companies_act(DATA_DIR / COMPANIES_ACT_PDF)
    out = PARSED_DIR / "companies_act_2013.json"
    save_parsed_act(act, out)
    total_sections = sum(len(ch.sections) for ch in act.chapters)
    print(f"Parsed {len(act.chapters)} chapters, {total_sections} sections -> {out}")
