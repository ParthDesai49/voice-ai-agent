"""All settings come from environment variables (or a local .env file)."""
import os
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://app:app@localhost:5432/repairdb")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "repair_agent")

# "offline" uses the keyword rules in rules.py (no API key, deterministic).
# "google_genai" or "groq" use a real model through LangChain.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "offline")
DEFAULT_MODELS = {"google_genai": "gemini-3.5-flash-lite", "groq": "openai/gpt-oss-20b"}
LLM_MODEL = os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(LLM_PROVIDER, "")
LLM_RPM = int(os.getenv("LLM_RPM", "10"))  # stay inside free-tier rate limits
LLM_FALLBACK = os.getenv("LLM_FALLBACK", "true").lower() == "true"

RETRIEVER = os.getenv("RETRIEVER", "bm25")  # "bm25" or "embeddings" (needs GOOGLE_API_KEY)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001")

SLOTS = ["09-11", "11-13", "14-16", "16-18"]
SLOT_LABELS = {"09-11": "9 to 11 AM", "11-13": "11 AM to 1 PM",
               "14-16": "2 to 4 PM", "16-18": "4 to 6 PM"}
MAX_NO_ANSWER = 2   # dial attempts
MAX_WRONG_KEY = 3
MAX_DETAIL_TURNS = 8


def visit_date() -> date:
    """The day we are confirming: tomorrow."""
    return date.today() + timedelta(days=1)
