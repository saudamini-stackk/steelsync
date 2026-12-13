"""Configuration loader for SteelSync backend."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = BASE_DIR / "backend"
DATA_DIR = BASE_DIR / "data"
PROMPTS_DIR = BASE_DIR / "prompts"
SCHEMAS_DIR = BASE_DIR / "schemas"
RESULTS_DIR = BASE_DIR / "results"
TESTS_DIR = BASE_DIR / "tests"
DOCS_DIR = BASE_DIR / "documentation"

# Load .env from project root if present
load_dotenv(BASE_DIR / ".env")

RESULTS_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_FAST_MODEL = os.getenv("GEMINI_FAST_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_REASONING_MODEL = os.getenv("GEMINI_REASONING_MODEL", "gemini-3.8-flash").strip()
GEMINI_FAST_TIMEOUT_SECONDS = float(os.getenv("GEMINI_FAST_TIMEOUT_SECONDS", "30"))
GEMINI_REASONING_TIMEOUT_SECONDS = float(os.getenv("GEMINI_REASONING_TIMEOUT_SECONDS", "90"))
GEMINI_BATCH_DELAY_SECONDS = float(os.getenv("GEMINI_BATCH_DELAY_SECONDS", "0.5"))

_raw_db = os.getenv("STEELSYNC_DB_PATH", str(DATA_DIR / "steelsync.db"))
DB_PATH = Path(_raw_db) if Path(_raw_db).is_absolute() else (BACKEND_DIR / _raw_db).resolve()

FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").strip()
_extra_origins = os.getenv("FRONTEND_ORIGINS", FRONTEND_ORIGIN)
FRONTEND_ORIGINS = [o.strip().rstrip("/") for o in _extra_origins.split(",") if o.strip()]

PUBLIC_DEMO_MODE = os.getenv("PUBLIC_DEMO_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}


def is_public_demo_mode() -> bool:
    """Return True when deployed as a strictly read-only public showcase."""
    return bool(PUBLIC_DEMO_MODE)


def is_gemini_configured() -> bool:
    """Return True only if a real non-placeholder Gemini API key is configured and demo mode is off."""
    if is_public_demo_mode():
        return False
    return bool(GEMINI_API_KEY and GEMINI_API_KEY != "your_gemini_api_key_here")
