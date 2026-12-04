from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


VALID_FORMATS = {"long", "short"}
VALID_STATUSES = {"uploading", "uploaded", "reconciliation_required"}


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
    seen = set()
    for entry in value["entries"]:
        if not isinstance(entry, dict):
            raise ValueError("Upload ledger có entry không hợp lệ.")
        key = str(entry.get("source_key", "")).strip()
        fmt = entry.get("format")
        status = entry.get("status")
        if not key or fmt not in VALID_FORMATS or status not in VALID_STATUSES:
            raise ValueError("Upload ledger có source_key, format hoặc status không hợp lệ.")
        identity = (key, fmt)
        if identity in seen:
            raise ValueError("Upload ledger có entry trùng source_key + format.")
        seen.add(identity)
        if status == "uploaded" and not str(entry.get("video_id", "")).strip():
            raise ValueError("Entry uploaded phải có YouTube video_id.")
        if "source_url" in entry and not isinstance(entry.get("source_url"), str):
            raise ValueError("Entry source_url phải là chuỗi nếu được cung cấp.")
    return value


def find_entry(ledger: dict[str, Any], key: str, video_format: str) -> dict[str, Any] | None:
    return next((entry for entry in ledger["entries"]
                 if entry.get("source_key") == key and entry.get("format") == video_format), None)


def record_entry(ledger: dict[str, Any], key: str, video_format: str, status: str,
                 video_id: str | None = None, url: str | None = None,
                 source_url: str | None = None) -> None:
    if not str(key).strip() or video_format not in VALID_FORMATS or status not in VALID_STATUSES:
        raise ValueError("Không thể ghi upload ledger với source key, format hoặc status không hợp lệ.")
    entry = find_entry(ledger, key, video_format)
    if entry is None:
        entry = {"source_key": key, "format": video_format}
        ledger["entries"].append(entry)
    entry["status"] = status
    if video_id:
        entry["video_id"] = video_id
    if url:
        entry["url"] = url
    if source_url:
        entry["source_url"] = source_url
    if status == "uploaded" and not str(entry.get("video_id", "")).strip():
        raise ValueError("Không thể đánh dấu uploaded khi thiếu YouTube video_id.")


def save_ledger(ledger: dict[str, Any], path: str | Path) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    # Validate before writing, then atomically replace the prior ledger.
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=file.parent,
            prefix=file.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            temp_name = handle.name
            json.dump(ledger, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        load_ledger(temp_name)
        os.replace(temp_name, file)
    finally:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)
