from __future__ import annotations
from typing import Any

def _word_count(value: str) -> int:
    return len(value.split())

def _text(script: dict[str, Any]) -> str:
    entries = script.get("sections") or script.get("beats") or []
    field = "narration" if script.get("format") == "long" else "dialogue"
    return " ".join(str(item.get(field, "")) for item in entries)

def auto_review_scripts(scripts: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Conservative deterministic gate; not a substitute for human judgment."""
    excluded = [str(x).casefold() for x in config.get("excluded_topics", []) if str(x).strip()]
    results = {}
    for key, fmt in (("long_video", "long"), ("short_video", "short")):
        script = scripts[key]
        text = _text(script)
        lowered = (text + " " + str(script.get("working_title", ""))).casefold()
        entries = script.get("sections") if fmt == "long" else script.get("beats")
        names = {str(x.get("name", "")).casefold() for x in (entries or [])}
        words = _word_count(text)
        title = str(script.get("working_title", "")).strip()
        notes = " ".join(str(x) for x in script.get("production_notes", [])).casefold()
        checked_exclusions = [x for x in excluded if x != "ai"]
        checks = {
            "title_length": 10 <= len(title) <= 90,
            "structure": ({"hook", "payoff", "cta"}.issubset(names) and len(entries or []) >= 6) if fmt == "long" else ({"hook", "punchline", "cta"}.issubset(names) and len(entries or []) >= 4),
            "word_count": words >= 450 if fmt == "long" else 50 <= words <= 150,
            "visual_descriptions": bool(entries) and all(str(x.get("visual", "")).strip() for x in (entries or [])),
            "fiction_notice": "hư cấu" in notes and "nhân vật" in notes,
            "excluded_topics_clear": not any(x in lowered for x in checked_exclusions),
            "source_headline_not_reused": not (len(str(scripts.get("source_topic", ""))) >= 8 and str(scripts.get("source_topic", "")).casefold() in lowered),
        }
        issues = [name for name, passed in checks.items() if not passed]
        passed = not issues
        script["status"] = "approved" if passed else "draft_needs_editorial_review"
        script["approval"] = {
            "approval_method": "automated_quality_gate" if passed else "not_approved",
            "passed": passed, "word_count": words, "checks": checks, "issues": issues,
            "notice": "Tự duyệt theo quy tắc cố định; không phải đánh giá ngữ nghĩa của biên tập viên."
        }
        results[fmt] = script["approval"]
    return results
