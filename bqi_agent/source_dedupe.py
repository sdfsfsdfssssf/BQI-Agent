from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit, urlunsplit


def normalize_source_url(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or "").lower()
        if not host:
            return raw.rstrip("/")
        port = f":{parts.port}" if parts.port else ""
        path = parts.path.rstrip("/")
        return urlunsplit((parts.scheme.lower(), host + port, path, parts.query, ""))
    except ValueError:
        return raw.rstrip("/")


def filter_reusable_source_ideas(ideas: Any, ledger: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Exclude sources already fully published or in an uncertain upload state.

    A partially published long/short pair remains eligible so the missing format
    can finish. An uncertain upload blocks the source until reconciled.
    """
    if not isinstance(ideas, list):
        return [], {"excluded_completed": 0, "excluded_uncertain": 0}
    entries = ledger.get("entries", []) if isinstance(ledger, dict) else []
    by_source: dict[str, dict[str, set[str]]] = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        key = normalize_source_url(entry.get("source_url") or entry.get("source_key"))
        if not key:
            continue
        state = by_source.setdefault(key, {"uploaded": set(), "uncertain": set()})
        status = entry.get("status")
        fmt = entry.get("format")
        if fmt not in {"long", "short"}:
            continue
        if status == "uploaded":
            state["uploaded"].add(fmt)
        elif status in {"uploading", "reconciliation_required"}:
            state["uncertain"].add(fmt)

    accepted: list[dict[str, Any]] = []
    completed = uncertain = 0
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        source = normalize_source_url(idea.get("source_url"))
        state = by_source.get(source, {"uploaded": set(), "uncertain": set()})
        if state["uncertain"]:
            uncertain += 1
            continue
        if state["uploaded"] == {"long", "short"}:
            completed += 1
            continue
        accepted.append(idea)
    return accepted, {"excluded_completed": completed, "excluded_uncertain": uncertain}
