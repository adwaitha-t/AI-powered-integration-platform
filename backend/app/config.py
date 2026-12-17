"""Settings, read once from environment variables (and backend/.env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
SANDBOX_TARGET = os.getenv("SANDBOX_TARGET", "fake").strip().lower()
SANDBOX_TIMEOUT_SECONDS = int(os.getenv("SANDBOX_TIMEOUT_SECONDS", "60"))
VAULT_KEY = os.getenv("VAULT_KEY", "").strip()
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / ".data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)


def ai_mode() -> str:
    """'gemini' when a key is set, otherwise 'mock' (canned sample output)."""
    return "gemini" if GEMINI_API_KEY else "mock"
