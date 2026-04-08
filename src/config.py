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

# LLM Configuration — supports OpenAI or Gemini (via OpenAI-compatible endpoint)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()  # "openai" or "gemini"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Resolved values based on provider
if LLM_PROVIDER == "gemini" and GEMINI_API_KEY:
    LLM_API_KEY = GEMINI_API_KEY
    LLM_MODEL = GEMINI_MODEL
    LLM_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
elif OPENAI_API_KEY:
    LLM_API_KEY = OPENAI_API_KEY
    LLM_MODEL = OPENAI_MODEL
    LLM_BASE_URL = None  # default OpenAI endpoint
else:
    LLM_API_KEY = ""
    LLM_MODEL = ""
    LLM_BASE_URL = None

COMPANIES_ACT_PDF = "Companies Act, 2013.pdf"
AMENDMENT_ACT_PDF = "Corporate Laws (Amendment) Act, 2026.pdf"
COMPANIES_RULES_PDF = "Companies Rules, 2014.pdf"
