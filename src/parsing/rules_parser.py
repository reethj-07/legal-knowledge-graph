"""
Parse the Companies (Incorporation) Rules, 2014 PDF.

The gazette is bilingual (Hindi primary, English secondary).  Automated
extraction of clean English prose is unreliable due to mixed fonts and
encodings.  We therefore use a curated mapping of rule numbers to their
titles and source sections in the Act, supplemented with whatever clean
text we can extract from the PDF.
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


@dataclass
class Rule:
    number: str
    title: str
    text: str
    source_section: str


@dataclass
class ParsedRules:
    name: str
    year: int
    rules: list[Rule] = field(default_factory=list)


# Curated mapping: rule number -> (English title, Companies Act section)
_RULE_TITLE_MAP: dict[str, tuple[str, str]] = {
    "1":  ("Short title and commencement", "1"),
    "2":  ("Definitions", "2"),
    "3":  ("One Person Company — eligibility and conditions", "3"),
    "4":  ("Nomination by subscriber or member of OPC", "3"),
    "5":  ("Penalty for contravention of OPC rules", "3"),
    "6":  ("Conversion of OPC to public or private company in certain cases", "18"),
    "7":  ("Conversion of private company to OPC", "18"),
    "8":  ("Undesirable names — determination of similarity and restrictions", "4"),
    "9":  ("Reservation of name", "4"),
    "10": ("Entrenchment provisions in articles", "5"),
    "11": ("Model articles from Schedule I", "5"),
    "12": ("Application for incorporation of companies", "7"),
    "13": ("Signatures on memorandum and articles of association", "7"),
    "14": ("Declaration by professionals at incorporation", "7"),
    "15": ("Affidavits from subscribers and first directors", "7"),
    "16": ("Particulars of each subscriber to be filed with Registrar", "7"),
    "17": ("Particulars and consent of first directors", "7"),
    "18": ("Certificate of incorporation", "7"),
    "19": ("Licence under section 8 for new companies with charitable objects", "8"),
    "20": ("Licence under section 8 for existing companies", "8"),
}


def _extract_text(pdf_path: Path) -> str:
    pages: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages.append(text)
    return "\n".join(pages)


def _clean_text(raw: str) -> str:
    """Remove page markers and gazette boilerplate."""
    text = _PAGE_MARKER_RE.sub("", raw)
    text = re.sub(r"^\d{1,3}\s*$", "", text, flags=re.MULTILINE)
    # Strip gazette header lines
    text = re.sub(
        r"^(?:THE GAZETTE OF INDIA|¹Hkkx.*|jftLVªh.*|EXTRAORDINARY|"
        r"PART II.*|PUBLISHED BY AUTHORITY|Hkkjr dk jkti.*)\s*$",
        "", text, flags=re.MULTILINE | re.IGNORECASE,
    )
    return text


def _extract_rule_text(text: str, rule_num: str) -> str:
    """Try to extract the raw text block for a given rule number."""
    pattern = re.compile(
        rf"(?:^|\n)\s*{re.escape(rule_num)}\.\s+",
        re.MULTILINE,
    )
    match = pattern.search(text)
    if not match:
        return ""

    start = match.start()
    next_num = str(int(rule_num) + 1)
    next_pattern = re.compile(rf"\n\s*{re.escape(next_num)}\.\s+", re.MULTILINE)
    next_match = next_pattern.search(text, pos=start + len(match.group()))
    end = next_match.start() if next_match else min(start + 3000, len(text))
    raw_block = text[start:end].strip()

    # Clean the block: remove non-ASCII Hindi characters, keep English
    lines = raw_block.split("\n")
    english_lines: list[str] = []
    for line in lines:
        ascii_ratio = sum(1 for c in line if ord(c) < 128) / max(len(line), 1)
        if ascii_ratio > 0.6:
            english_lines.append(line.strip())
    return "\n".join(english_lines)[:2000]


def parse_companies_rules(pdf_path: Path) -> ParsedRules:
    """Parse the Companies Rules, 2014 PDF."""
    raw = _extract_text(pdf_path)
    text = _clean_text(raw)

    parsed = ParsedRules(
        name="Companies (Incorporation) Rules",
        year=2014,
    )

    for rule_num, (title, source_sec) in _RULE_TITLE_MAP.items():
        rule_text = _extract_rule_text(text, rule_num)
        parsed.rules.append(Rule(
            number=rule_num,
            title=title,
            text=rule_text,
            source_section=source_sec,
        ))

    log.info("Parsed %d rules", len(parsed.rules))
    return parsed


def save_parsed_rules(rules: ParsedRules, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(asdict(rules), f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    from src.config import DATA_DIR, PARSED_DIR, COMPANIES_RULES_PDF

    rules = parse_companies_rules(DATA_DIR / COMPANIES_RULES_PDF)
    out = PARSED_DIR / "companies_rules_2014.json"
    save_parsed_rules(rules, out)
    with_text = sum(1 for r in rules.rules if r.text)
    print(f"Parsed {len(rules.rules)} rules ({with_text} with extracted text) -> {out}")
