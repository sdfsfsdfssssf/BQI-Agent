from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any


def _json_object(raw: str, label: str) -> dict[str, Any]:
    value: Any = json.loads(raw)
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def validate_production_inputs(
    source_evidence_raw: str,
    editorial_approval_raw: str,
    speaker_map_raw: str,
    *,
    source_evidence_valid: bool,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    ready = source_evidence_valid
    if not source_evidence_valid:
        reasons.append(
            "source evidence failed validation; check the source-evidence step above "
            "for the exact field-level errors"
        )

    try:
        evidence = _json_object(source_evidence_raw, "source evidence")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        evidence = {}
        ready = False
        reasons.append(f"source evidence: {exc}")

    speakers = {
        str(segment.get("speaker", "")).strip()
        for segment in evidence.get("segments", [])
        if isinstance(segment, dict) and str(segment.get("speaker", "")).strip()
    }
    try:
        mapping = _json_object(speaker_map_raw, "speaker map")
        if not mapping:
            raise ValueError("speaker map must not be empty")
        normalized_keys = {str(key).strip() for key in mapping}
        missing = sorted(speakers - normalized_keys)
        invalid = [
            key for key, value in mapping.items()
            if not str(key).strip() or not isinstance(value, str) or not value.strip()
        ]
        if missing:
            raise ValueError("missing character voice mappings: " + ", ".join(missing))
        if invalid:
            raise ValueError("speaker map contains blank keys or voice names")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        ready = False
        reasons.append(f"speaker map: {exc}")

    try:
        approval = _json_object(editorial_approval_raw, "editorial approval")
        if approval.get("decision") != "approved":
            raise ValueError("explicit editorial approval decision is missing")
        if not str(approval.get("reviewer", "")).strip():
            raise ValueError("reviewer is missing")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", str(approval.get("script_sha256", "")).strip()):
            raise ValueError("script_sha256 must be a 64-character SHA-256 hex digest")
        if not {"long", "short"}.issubset(set(approval.get("approved_formats") or [])):
            raise ValueError("both long and short must be approved")
        approval_title = str(approval.get("matched_trend_title", "")).strip()
        if not approval_title:
            raise ValueError("matched_trend_title is missing")
        evidence_title = str(evidence.get("matched_trend_title", "")).strip()
        if evidence_title and approval_title.casefold() != evidence_title.casefold():
            raise ValueError("editorial approval trend does not match the supplied source evidence")
        approved_formats = approval.get("approved_formats")
        if not isinstance(approved_formats, list) or not {"long", "short"}.issubset(set(approved_formats)):
            raise ValueError("both long and short must be explicitly approved")
        try:
            timestamp = datetime.fromisoformat(str(approval.get("approved_at", "")).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("approved_at must be ISO-8601") from exc
        if timestamp.tzinfo is None:
            raise ValueError("approved_at must include a timezone")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        ready = False
        reasons.append(f"editorial approval: {exc}")

    return ready and not reasons, reasons


def _load_input(raw_name: str, path_name: str, default_path: str,
                *, fallback_on_invalid_json_object: bool = False) -> str:
    raw = os.environ.get(raw_name, "").strip()
    if raw and not fallback_on_invalid_json_object:
        return raw
    if raw:
        try:
            value = json.loads(raw)
            if isinstance(value, str):
                value = json.loads(value)
            if isinstance(value, dict):
                return raw
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
    path = os.environ.get(path_name, default_path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read().strip()
    except FileNotFoundError:
        return ""
    except OSError as exc:
        print(f"Input fallback warning ({path_name}): {type(exc).__name__}: {exc}")
        return ""


def main() -> int:
    ready, reasons = validate_production_inputs(
        _load_input("BQI_SOURCE_EVIDENCE_JSON", "BQI_SOURCE_EVIDENCE_PATH", "input/source_evidence.json", fallback_on_invalid_json_object=True),
        _load_input("BQI_EDITORIAL_APPROVAL_JSON", "BQI_EDITORIAL_APPROVAL_PATH", "input/editorial_approval.json", fallback_on_invalid_json_object=True),
        _load_input("BQI_TTS_SPEAKER_MAP_JSON", "BQI_TTS_SPEAKER_MAP_PATH", "input/speaker_voice_map.json", fallback_on_invalid_json_object=True),
        source_evidence_valid=os.environ.get("SOURCE_EVIDENCE_VALID") == "true",
    )
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"ready={'true' if ready else 'false'}\n")
    print("Production inputs:", "ready" if ready else "not ready; research-only mode")
    for reason in reasons:
        print(" -", reason)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
