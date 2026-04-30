"""Send (audio file, STT transcript) to Gemini, parse back JSON of transcription errors."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import google.generativeai as genai

from .config import GEMINI_MODEL, GOOGLE_API_KEY

genai.configure(api_key=GOOGLE_API_KEY)

PROMPT = """Sen bir Speech-to-Text (STT) kalite denetçisisin. Türkçe çağrı kaydını dinle ve aynı çağrıdan elde edilen STT transkriptindeki müşteri (user) sözlerini karşılaştır. Sadece müşterinin sözlerindeki STT hatalarını bul. Asistanın (agent) sesini değerlendirmeye alma.

İki tür hata raporla:
1. not_hearing: müşteri bir şey söyledi ama transkriptte hiç (veya boş) yer almadı.
2. misunderstanding: müşteri X dedi ama transkript Y olarak kaydetti (kelime / ifade bazında).

Her hata için şu alanları döndür:
- timestamp: çağrı başından itibaren saniye (örn 23.5)
- said: müşterinin gerçekte söylediği kelime / ifade (sadece hatalı bölüm, tüm cümle değil)
- heard: STT'nin kaydettiği (boş ise "")
- error_type: "not_hearing" veya "misunderstanding"

Yanıtın yalnızca bir JSON array olsun. Hata yoksa boş array []. Format:
[{"timestamp": 12.3, "said": "evet aktarın", "heard": "evet", "error_type": "misunderstanding"}]

İşte STT transkripti:
---
__TRANSCRIPT__
---
"""


def analyze(audio_path: Path, transcript: str) -> list[dict[str, Any]]:
    """Returns list of error dicts. Raises on hard failures."""
    if not transcript.strip():
        return []

    # Auto-detect mime type from extension. tr-app returns .wav per-track,
    # app.freyavoice.ai returns .mp3 mixed.
    suffix = audio_path.suffix.lower()
    mime = {
        ".wav": "audio/wav",
        ".mp3": "audio/mp3",
        ".m4a": "audio/mp4",
        ".ogg": "audio/ogg",
        ".flac": "audio/flac",
    }.get(suffix, "audio/mp3")
    audio_file = genai.upload_file(path=str(audio_path), mime_type=mime)
    while audio_file.state.name == "PROCESSING":
        time.sleep(1)
        audio_file = genai.get_file(audio_file.name)
    if audio_file.state.name != "ACTIVE":
        raise RuntimeError(f"audio upload failed: state={audio_file.state.name}")

    try:
        model = genai.GenerativeModel(GEMINI_MODEL)
        prompt = PROMPT.replace("__TRANSCRIPT__", transcript)
        resp = model.generate_content(
            [prompt, audio_file],
            generation_config={
                "temperature": 0.0,
                "response_mime_type": "application/json",
            },
            request_options={"timeout": 600},
        )
    finally:
        try:
            genai.delete_file(audio_file.name)
        except Exception:
            pass

    text = resp.text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)
