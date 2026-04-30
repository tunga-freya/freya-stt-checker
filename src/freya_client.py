"""Thin client for Freya Voice AI REST API: list calls, get details, download recordings."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests

from .config import AUDIO_DIR, FREYA_API_KEY, FREYA_API_URL, TRANSCRIPT_DIR


# Cloudflare blocks the default `python-requests/X.Y` UA on tr-app.freyavoice.ai
# with a 1010 challenge. Send a plausible browser UA on every request.
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {FREYA_API_KEY}",
        "User-Agent": _UA,
    }


def list_recent_calls(limit: int) -> list[dict[str, Any]]:
    """Return the most recent `limit` calls, sorted by startedAt desc.

    Tries `/api/v2/calls` (plural, app.freyavoice.ai) and falls back to
    `/api/v2/call` (singular, tr-app.freyavoice.ai).
    """
    limit = min(limit, 100)
    params = {"limit": limit, "sortBy": "startedAt", "sortOrder": "desc"}
    last_resp = None
    for path in ("/api/v2/calls", "/api/v2/call"):
        r = requests.get(
            f"{FREYA_API_URL}{path}",
            headers=_headers(),
            params=params,
            timeout=30,
        )
        last_resp = r
        if r.status_code == 200:
            data = r.json()
            calls = (
                data.get("calls")
                or data.get("data", {}).get("calls")
                or data.get("data", {}).get("result", {}).get("calls")
                or []
            )
            if calls:
                return calls
    if last_resp is not None:
        last_resp.raise_for_status()
    return []


def get_call_detail(call_id: str) -> dict[str, Any]:
    """Fetch full call detail (transcript + messages)."""
    r = requests.get(
        f"{FREYA_API_URL}/api/v2/call/{call_id}",
        headers=_headers(),
        timeout=30,
    )
    r.raise_for_status()
    body = r.json()
    return (
        body.get("call")
        or body.get("data", {}).get("call")
        or body.get("data", {}).get("result", {}).get("call")
        or body
    )


def _try_download(url: str) -> bytes | None:
    """GET a recording URL. Returns body on success, None when the API returns
    its 200-but-empty / 404-with-JSON 'recording not found' shape.
    """
    r = requests.get(url, headers=_headers(), timeout=120)
    if r.status_code != 200:
        return None
    content = r.content
    # API sometimes returns 200 with a tiny JSON error body; treat that as missing.
    if len(content) < 10_000:
        try:
            err = json.loads(content)
            if isinstance(err, dict) and not err.get("success", True):
                return None
        except (json.JSONDecodeError, ValueError):
            pass
    return content


def download_recording(call_id: str) -> Path | None:
    """Download the call's audio recording.

    Tries three variants in order, since different deployments store audio
    differently:

    1. Plain `/recording` - returns a single mixed MP3 (app.freyavoice.ai).
    2. `?track=user` - per-track WAV (tr-app.freyavoice.ai layout).
    3. `?track=assistant` - assistant-only WAV (last resort).

    Returns the local path on success, None when no recording is available
    in any variant.
    """
    base_url = f"{FREYA_API_URL}/api/v2/call/{call_id}/recording"
    attempts = [
        ("", ".mp3"),
        ("?track=user", ".wav"),
        ("?track=assistant", ".wav"),
    ]
    for query, ext in attempts:
        body = _try_download(base_url + query)
        if body is None:
            continue
        path = AUDIO_DIR / f"{call_id}{ext}"
        path.write_bytes(body)
        return path
    return None


def save_transcript(call_id: str, call: dict[str, Any]) -> str:
    """Build a [timestamp] role: text transcript and save it. Returns the text."""
    lines = []
    for m in call.get("messages") or []:
        if m.get("role") == "system":
            continue
        text = (m.get("message") or m.get("content") or m.get("text") or "").strip()
        if not text:
            continue
        ts = m.get("secondsFromStart")
        ts_str = f"{ts:.1f}s" if ts is not None else "?s"
        lines.append(f"[{ts_str}] {m.get('role', '?')}: {text}")
    transcript = "\n".join(lines) or call.get("transcript", "")
    (TRANSCRIPT_DIR / f"{call_id}.txt").write_text(transcript, encoding="utf-8")
    return transcript
