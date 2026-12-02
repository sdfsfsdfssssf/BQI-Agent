from __future__ import annotations

import re
from typing import Any


def _word_count(value: str) -> int:
    return len(value.split())


def _text(script: dict[str, Any]) -> str:
    entries = script.get("sections") or script.get("beats") or []
    field = "narration" if script.get("format") == "long" else "dialogue"
    return " ".join(str(item.get(field, "")) for item in entries)


def _source_evidence_ok(evidence: Any) -> bool:
    """Require verifiable source material, not merely an RSS headline."""
    if not isinstance(evidence, dict):
        return False
    source_url = str(evidence.get("source_url", "")).strip()
    platform = str(evidence.get("platform", "")).strip()
    content = str(evidence.get("transcript") or evidence.get("summary") or "").strip()
    verified = evidence.get("content_verified") is True
    return (
        source_url.startswith(("https://", "http://"))
        and bool(platform)
        and len(content) >= 120
        and verified
    )


def _meaningful_terms(value: str) -> set[str]:
    stop = {
        "đang", "được", "trong", "những", "chúng", "mình", "người", "của",
        "với", "một", "các", "này", "that", "this", "from", "with", "have",
        "about", "their", "there", "video", "content", "source",
    }
    words = re.findall(r"[a-zA-ZÀ-ỹ0-9]{4,}", value.casefold())
    return {word for word in words if word not in stop}


def auto_review_scripts(scripts: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """Conservative gate. RSS headlines alone can never approve a script."""
    evidence = scripts.get("source_evidence")
    source_ok = _source_evidence_ok(evidence)
    source_text = ""
    if isinstance(evidence, dict):
        source_text = str(evidence.get("transcript") or evidence.get("summary") or "")
    source_terms = _meaningful_terms(source_text)
    results = {}
    excluded = [str(x).casefold() for x in config.get("excluded_topics", []) if str(x).strip()]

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
        script_terms = _meaningful_terms(text + " " + title)
        overlap = source_terms & script_terms
        checks = {
            "title_length": 10 <= len(title) <= 90,
            "structure": ({"hook", "payoff", "cta"}.issubset(names) and len(entries or []) >= 6) if fmt == "long" else ({"hook", "punchline", "cta"}.issubset(names) and len(entries or []) >= 4),
            "word_count": words >= 450 if fmt == "long" else 50 <= words <= 150,
            "visual_descriptions": bool(entries) and all(str(x.get("visual", "")).strip() for x in (entries or [])),
            "fiction_notice": "hư cấu" in notes and "nhân vật" in notes,
            "excluded_topics_clear": not any(x in lowered for x in checked_exclusions),
            "source_evidence_verified": source_ok,
            "script_uses_source_terms": source_ok and len(overlap) >= 3,
        }
        issues = [name for name, passed in checks.items() if not passed]
        passed = not issues
        script["status"] = "approved" if passed else "draft_needs_source_and_editorial_review"
        script["approval"] = {
            "approval_method": "automated_quality_gate" if passed else "not_approved",
            "passed": passed,
            "word_count": words,
            "checks": checks,
            "source_term_overlap_count": len(overlap),
            "issues": issues,
            "notice": "Kiểm tra từ khóa không chứng minh bản dịch chính xác; cần đối chiếu ngữ nghĩa, hình ảnh và lời thoại với nguồn.",
        }
        results[fmt] = script["approval"]
    return results
