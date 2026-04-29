"""Render errors.json -> markdown table."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from .config import ERRORS_PATH, FREYA_API_URL, TABLE_PATH


def render(workspace_id: str, calls_meta: dict[str, dict[str, Any]]) -> str:
    errors = json.loads(ERRORS_PATH.read_text(encoding="utf-8"))
    rows = []
    for cid, r in errors.items():
        if "errors" not in r:
            continue
        link = f"{FREYA_API_URL}/calls?workspaceId={workspace_id}&id={cid}"
        meta = calls_meta.get(cid, {})
        started = (meta.get("startedAt") or "")[:16].replace("T", " ")
        for e in r["errors"]:
            rows.append(
                {
                    "cid": cid,
                    "link": link,
                    "started": started,
                    "ts": e.get("timestamp"),
                    "said": e.get("said") or "",
                    "heard": e.get("heard") or "",
                    "type": e.get("error_type") or "?",
                }
            )

    rows.sort(key=lambda r: (r["started"], r["ts"] or 0))

    out = ["| Call | Date | Time | Customer said | STT heard | Type |", "|---|---|---|---|---|---|"]
    for r in rows:
        said = r["said"].replace("|", "\\|")
        heard = r["heard"].replace("|", "\\|") or "_(none)_"
        ts = f"{r['ts']:.1f}s" if r["ts"] is not None else "?"
        out.append(f"| [{r['cid'][:8]}]({r['link']}) | {r['started']} | {ts} | `{said}` | `{heard}` | {r['type']} |")

    md = "\n".join(out)

    # Summary
    total = len(rows)
    by_type = Counter(r["type"] for r in rows)
    by_call = Counter(r["cid"][:8] for r in rows)
    summary = [
        "",
        "",
        "## Summary",
        "",
        f"Total errors: **{total}**",
        "",
    ]
    for t, c in by_type.most_common():
        summary.append(f"- {t}: {c}")
    summary.append("")
    summary.append("Per-call counts:")
    summary.append("")
    for cs, c in by_call.most_common():
        summary.append(f"- {cs}: {c}")

    md += "\n".join(summary)

    TABLE_PATH.write_text(md, encoding="utf-8")
    return md
