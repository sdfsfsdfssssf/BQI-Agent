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


def _format_source_urls(idea: dict[str, Any]) -> dict[str, str]:
    """Resolve the distinct source URL assigned to each output format."""
    scripts = idea.get("scripts") or {}
    evidence = scripts.get("source_evidence") or {}
    if isinstance(evidence, dict):
        long_source = evidence.get("long_video_source") or {}
        short_source = evidence.get("short_video_source") or {}
        long_url = normalize_source_url(long_source.get("source_url")) if isinstance(long_source, dict) else ""
        short_url = normalize_source_url(short_source.get("source_url")) if isinstance(short_source, dict) else ""
        if long_url and short_url:
            return {"long": long_url, "short": short_url}
    legacy_url = normalize_source_url(idea.get("source_url"))
    return {"long": legacy_url, "short": legacy_url}


def filter_reusable_source_ideas(ideas: Any, ledger: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Deduplicate each format against the exact source URL used for that format.

    A pair with one successfully uploaded format remains eligible so the other
    format can finish. Any uncertain upload blocks the pair until reconciled.
    Reusing one source in the opposite format is blocked to avoid channel duplicates.
    """
    if not isinstance(ideas, list):
        return [], {"excluded_completed": 0, "excluded_uncertain": 0, "excluded_reused": 0}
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
    completed = uncertain = reused = 0
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        source_urls = _format_source_urls(idea)
        states = {
            fmt: by_source.get(url, {"uploaded": set(), "uncertain": set()})
            for fmt, url in source_urls.items() if url
        }
        if any(state["uncertain"] for state in states.values()):
            uncertain += 1
            continue
        # Do not repurpose a source already published in the opposite format.
        distinct_sources = bool(
            source_urls.get("long") and source_urls.get("short")
            and source_urls["long"] != source_urls["short"]
        )
        if distinct_sources and any(
            state["uploaded"] - {fmt}
            for fmt, state in states.items()
        ):
            reused += 1
            continue
        if all(
            fmt in states.get(fmt, {"uploaded": set()})["uploaded"]
            for fmt in ("long", "short")
        ):
            completed += 1
            continue
        accepted.append(idea)
    return accepted, {
        "excluded_completed": completed,
        "excluded_uncertain": uncertain,
        "excluded_reused": reused,
    }
