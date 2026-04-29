"""Entry point: list calls -> download audio -> analyze with Gemini -> write table."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import freya_client as freya
from . import gemini, table
from .config import (
    AUDIO_DIR,
    ERRORS_PATH,
    NUM_CALLS,
    OUT_DIR,
    validate,
)


def fetch_calls() -> tuple[list[dict], dict[str, dict]]:
    """List calls, download audio, fetch transcripts. Return only calls with audio."""
    print(f"Listing last {NUM_CALLS * 3} calls (will keep first {NUM_CALLS} with audio)...")
    raw = freya.list_recent_calls(limit=NUM_CALLS * 3)

    kept = []
    meta: dict[str, dict] = {}
    for c in raw:
        cid = c["id"]
        path = freya.download_recording(cid)
        if not path:
            print(f"  skip {cid[:8]} (no audio)")
            continue
        try:
            detail = freya.get_call_detail(cid)
        except Exception as e:
            print(f"  skip {cid[:8]} (detail fetch failed: {e})")
            path.unlink(missing_ok=True)
            continue
        transcript = freya.save_transcript(cid, detail)
        if not transcript.strip():
            print(f"  skip {cid[:8]} (empty transcript)")
            path.unlink(missing_ok=True)
            continue

        meta[cid] = {
            "startedAt": detail.get("startedAt") or c.get("startedAt"),
            "duration": detail.get("duration") or c.get("duration"),
            "transcript": transcript,
            "audioPath": str(path),
        }
        kept.append(cid)
        print(f"  ok   {cid[:8]} {detail.get('duration')}s")
        if len(kept) >= NUM_CALLS:
            break

    if not kept:
        sys.exit("No calls with recordings found in this workspace.")

    return kept, meta


def analyze_all(call_ids: list[str], meta: dict[str, dict]) -> dict[str, dict]:
    """Run Gemini analysis on each call, in parallel."""
    print(f"\nAnalyzing {len(call_ids)} calls with Gemini...")
    results: dict[str, dict] = {}

    def _one(cid: str) -> tuple[str, dict]:
        try:
            audio = Path(meta[cid]["audioPath"])
            errs = gemini.analyze(audio, meta[cid]["transcript"])
            return cid, {"errors": errs}
        except Exception as e:
            return cid, {"error": str(e)}

    with ThreadPoolExecutor(max_workers=4) as ex:
        for fut in as_completed(ex.submit(_one, cid) for cid in call_ids):
            cid, r = fut.result()
            results[cid] = r
            tag = (
                f"{len(r['errors'])} errors"
                if "errors" in r
                else f"FAILED ({r['error']})"
            )
            print(f"  {cid[:8]} -> {tag}")

    ERRORS_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def main() -> int:
    validate()
    call_ids, meta = fetch_calls()
    analyze_all(call_ids, meta)

    # Use the workspace id from any call's link reference
    sample_cid = next(iter(meta))
    workspace_id = _detect_workspace_id() or "WORKSPACE_ID"
    md = table.render(workspace_id, meta)

    print()
    print("=" * 60)
    print(md.split("## Summary")[0].rstrip())
    print()
    print(md[md.find("## Summary"):])
    print()
    print(f"Saved table to {OUT_DIR / 'error_table.md'}")
    print(f"Saved raw errors to {ERRORS_PATH}")
    return 0


def _detect_workspace_id() -> str | None:
    """Best-effort: hit /workspaces and pick the first one."""
    try:
        import requests

        from .config import FREYA_API_KEY, FREYA_API_URL

        r = requests.get(
            f"{FREYA_API_URL}/api/v2/workspaces",
            headers={"Authorization": f"Bearer {FREYA_API_KEY}"},
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            ws = data.get("workspaces") or data.get("data") or []
            if ws:
                return ws[0].get("id")
    except Exception:
        pass
    return None


if __name__ == "__main__":
    sys.exit(main())
