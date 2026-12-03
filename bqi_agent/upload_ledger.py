from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def source_key(idea: dict[str, Any], manifest: dict[str, Any]) -> str:
    source = manifest.get("source_video_metadata") or {}
    video_id = str(source.get("video_id", "")).strip()
    platform = str(source.get("platform", "")).strip().casefold()
    url = str(source.get("source_url") or idea.get("source_url") or "").strip()
    if video_id:
        return f"{platform}:{video_id}" if platform else video_id
    return url


def load_ledger(path: str | Path) -> dict[str, Any]:
    file = Path(path)
    if not file.is_file():
        return {"version": 1, "entries": []}
    value = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("version") != 1 or not isinstance(value.get("entries"), list):
        raise ValueError("Upload ledger không đúng schema version 1.")
    for entry in value["entries"]:
        if not isinstance(entry, dict) or not entry.get("source_key") or entry.get("format") not in {"long", "short"}:
            raise ValueError("Upload ledger có entry không hợp lệ.")
    return value


def find_entry(ledger: dict[str, Any], key: str, video_format: str) -> dict[str, Any] | None:
    return next((entry for entry in ledger["entries"]
                 if entry.get("source_key") == key and entry.get("format") == video_format), None)


def record_entry(ledger: dict[str, Any], key: str, video_format: str, status: str,
                 video_id: str | None = None, url: str | None = None) -> None:
    entry = find_entry(ledger, key, video_format)
    if entry is None:
        entry = {"source_key": key, "format": video_format}
        ledger["entries"].append(entry)
    entry["status"] = status
    if video_id:
        entry["video_id"] = video_id
    if url:
        entry["url"] = url


def save_ledger(ledger: dict[str, Any], path: str | Path) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
