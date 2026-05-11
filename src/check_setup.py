"""Pre-flight smoke test: validates env vars + tests connectivity to both APIs.

Run before the first real run to catch setup mistakes early.

    python -m src.check_setup
"""
from __future__ import annotations

import sys

import google.generativeai as genai
import requests

from .config import (
    FREYA_API_KEY,
    FREYA_API_URL,
    GEMINI_MODEL,
    GOOGLE_API_KEY,
    NUM_CALLS,
    validate,
)
from .freya_client import _headers


def _ok(msg: str) -> None:
    print(f"  [ok]  {msg}")


def _fail(msg: str) -> None:
    print(f"  [!!]  {msg}")


def check_python() -> bool:
    v = sys.version_info
    if (v.major, v.minor) < (3, 10):
        _fail(f"Python {v.major}.{v.minor} too old. Need 3.10+ (PEP 604 union syntax).")
        return False
    _ok(f"Python {v.major}.{v.minor}.{v.micro}")
    return True


def check_env() -> bool:
    print("\n== Env vars ==")
    try:
        validate()
    except SystemExit as e:
        _fail(str(e))
        return False
    _ok(f"FREYA_API_URL = {FREYA_API_URL}")
    _ok(f"FREYA_API_KEY = {FREYA_API_KEY[:8]}...{FREYA_API_KEY[-4:]}")
    _ok(f"GOOGLE_API_KEY = {GOOGLE_API_KEY[:8]}...{GOOGLE_API_KEY[-4:]}")
    _ok(f"GEMINI_MODEL = {GEMINI_MODEL}")
    _ok(f"NUM_CALLS = {NUM_CALLS}")
    return True


def check_freya() -> bool:
    print("\n== Freya API ==")
    for path in ("/api/v2/calls", "/api/v2/call"):
        try:
            r = requests.get(
                f"{FREYA_API_URL}{path}",
                headers=_headers(),
                params={"limit": 1},
                timeout=20,
            )
        except requests.RequestException as e:
            _fail(f"{path}: network error: {e}")
            continue
        if r.status_code == 200:
            _ok(f"{path} reachable (200)")
            return True
        if r.status_code == 401:
            _fail(f"{path}: 401 unauthorized. FREYA_API_KEY rejected.")
            return False
        if r.status_code == 403:
            _fail(f"{path}: 403 forbidden. Wrong workspace? Wrong env (prod vs staging)?")
            return False
        _fail(f"{path}: HTTP {r.status_code}")
    return False


def check_gemini() -> bool:
    print("\n== Gemini API ==")
    try:
        genai.configure(api_key=GOOGLE_API_KEY)
        model = genai.GenerativeModel(GEMINI_MODEL)
        resp = model.generate_content("ping", request_options={"timeout": 30})
        if resp and resp.text:
            _ok(f"{GEMINI_MODEL} responded ({len(resp.text)} chars)")
            return True
        _fail("Gemini returned empty response.")
        return False
    except Exception as e:
        msg = str(e)
        if "API_KEY_INVALID" in msg or "API key not valid" in msg:
            _fail("GOOGLE_API_KEY rejected. Re-get from https://aistudio.google.com/apikey")
        elif "404" in msg and GEMINI_MODEL:
            _fail(f"Model '{GEMINI_MODEL}' not found. Try 'gemini-3-flash-preview' or 'gemini-3-pro-preview'.")
        else:
            _fail(f"{type(e).__name__}: {msg[:200]}")
        return False


def main() -> int:
    print("Freya STT Checker — setup smoke test\n")
    print("== Python ==")
    checks = [
        check_python(),
        check_env(),
        check_freya(),
        check_gemini(),
    ]
    print()
    if all(checks):
        print("All checks passed. You can now run:  python -m src.run")
        return 0
    print("One or more checks failed. Fix the issues above before running src.run.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
