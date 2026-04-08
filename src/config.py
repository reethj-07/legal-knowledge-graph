from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data" / "raw"))
PARSED_DIR = BASE_DIR / "data" / "parsed"

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "legal_kg_password")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")

COMPANIES_ACT_PDF = "Companies Act, 2013.pdf"
AMENDMENT_ACT_PDF = "Corporate Laws (Amendment) Act, 2026.pdf"
COMPANIES_RULES_PDF = "Companies Rules, 2014.pdf"
