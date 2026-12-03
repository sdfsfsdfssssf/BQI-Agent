from __future__ import annotations

from typing import Any

from .editorial_approval import scripts_sha256


def is_release_candidate(idea: Any) -> bool:
    """Return true only for source-verified scripts passed by an approved release gate."""
    if not isinstance(idea, dict):
        return False
    if idea.get("source_content_verified") is not True:
        return False
    if idea.get("production_mode") != "source_led_verified":
        return False
    scripts = idea.get("scripts")
    if not isinstance(scripts, dict):
        return False
    expected_hash = scripts_sha256(scripts)
    for key in ("long_video", "short_video"):
        script = scripts.get(key)
        if not isinstance(script, dict):
            return False
        approval = script.get("approval")
        if not isinstance(approval, dict):
            return False
        checks = approval.get("checks")
        if not (
            script.get("status") == "approved"
            and approval.get("approval_method") in {"hash_bound_human_editorial_review", "automated_quality_gate"}
            and approval.get("passed") is True
            and approval.get("script_sha256") == expected_hash
            and bool(str(approval.get("reviewer", "")).strip())
            and bool(str(approval.get("approved_at", "")).strip())
            and isinstance(checks, dict)
            and bool(checks)
            and all(value is True for value in checks.values())
        ):
            return False
    return True


def select_release_candidate(ideas: Any) -> dict[str, Any] | None:
    if not isinstance(ideas, list):
        return None
    return next((idea for idea in ideas if is_release_candidate(idea)), None)
