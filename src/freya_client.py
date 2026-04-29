"""Thin client for Freya Voice AI REST API: list calls, get details, download recordings."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests

from .config import AUDIO_DIR, FREYA_API_KEY, FREYA_API_URL, TRANSCRIPT_DIR


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {FREYA_API_KEY}"}


def list_recent_calls(limit: int) -> list[dict[str, Any]]:
    """Return the most recent `limit` calls, sorted by startedAt desc."""
    r = requests.get(
        f"{FREYA_API_URL}/api/v2/calls",
        headers=_headers(),
        params={"limit": limit, "sortBy": "startedAt", "sortOrder": "desc"},
        timeout=30,
    )
    r.raise_for_status()
    data = r.json()
    return data.get("calls") or data.get("data", {}).get("calls") or []


def get_call_detail(call_id: str) -> dict[str, Any]:
    """Fetch full call detail (transcript + messages)."""
    r = requests.get(
        f"{FREYA_API_URL}/api/v2/call/{call_id}",
        headers=_headers(),
        timeout=30,
    )
    r.raise_for_status()
    body = r.json()
    return body.get("call") or body


def download_recording(call_id: str) -> Path | None:
    """Download the call's MP3. Returns path on success, None if no recording."""
    path = AUDIO_DIR / f"{call_id}.mp3"
    r = requests.get(
        f"{FREYA_API_URL}/api/v2/call/{call_id}/recording",
        headers=_headers(),
        timeout=120,
        stream=True,
    )
    if r.status_code != 200:
        return None
    content = r.content
    # The API returns a 200 with a tiny JSON error body when there's no recording.
    if len(content) < 10_000:
        try:
            err = json.loads(content)
            if isinstance(err, dict) and not err.get("success", True):
                return None
        except (json.JSONDecodeError, ValueError):
            pass
    path.write_bytes(content)
    return path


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
