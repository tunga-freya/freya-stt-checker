"""Load env config and provide module-level constants."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

FREYA_API_URL = os.environ.get("FREYA_API_URL", "https://app.freyavoice.ai").rstrip("/")
FREYA_API_KEY = os.environ.get("FREYA_API_KEY", "")
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3-pro-preview")
NUM_CALLS = int(os.environ.get("NUM_CALLS", "10"))

OUT_DIR = ROOT / "output"
AUDIO_DIR = OUT_DIR / "audio"
TRANSCRIPT_DIR = OUT_DIR / "transcripts"
ERRORS_PATH = OUT_DIR / "errors.json"
TABLE_PATH = OUT_DIR / "error_table.md"


def validate() -> None:
    missing = []
    if not FREYA_API_KEY or FREYA_API_KEY.startswith("fak_REPLACE"):
        missing.append("FREYA_API_KEY")
    if not GOOGLE_API_KEY or GOOGLE_API_KEY.startswith("AIza_REPLACE"):
        missing.append("GOOGLE_API_KEY")
    if missing:
        sys.exit(
            "ERROR: missing required env vars: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill them in."
        )
    OUT_DIR.mkdir(exist_ok=True)
    AUDIO_DIR.mkdir(exist_ok=True)
    TRANSCRIPT_DIR.mkdir(exist_ok=True)
