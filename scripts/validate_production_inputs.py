from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any


def _json_value(raw: str, label: str) -> Any:
    """Parse JSON configuration, tolerating common Markdown/quoted copy-paste wrappers."""
    candidate = raw.strip()
    if candidate.startswith(chr(96) * 3):
        candidate = re.sub(r"^" + re.escape(chr(96) * 3) + r"(?:json)?\s*", "", candidate, flags=re.IGNORECASE)
        candidate = re.sub(r"\s*" + re.escape(chr(96) * 3) + r"$", "", candidate)
    try:
        value: Any = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{label} is not valid JSON (line {exc.lineno}, column {exc.colno})"
        ) from exc
    if isinstance(value, str):
        try:
            value = json.loads(value.strip())
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{label} contains a quoted value that is not valid nested JSON "
                f"(line {exc.lineno}, column {exc.colno})"
            ) from exc
    return value


def _json_object(raw: str, label: str) -> dict[str, Any]:
    value = _json_value(raw, label)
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
        evidence_value = _json_value(source_evidence_raw, "source evidence")
        if isinstance(evidence_value, dict):
            evidence_items = [evidence_value]
        elif isinstance(evidence_value, list) and evidence_value and all(isinstance(x, dict) for x in evidence_value):
            evidence_items = evidence_value
        else:
            raise ValueError("source evidence must be an object or a non-empty array of objects")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        evidence_items = []
        ready = False
        reasons.append(f"source evidence: {exc}")

    # Malformed evidence must become a blocked/research-only result, not crash
    # this preflight step while trying to enumerate a null or non-list segments field.
    speakers: set[str] = set()
    for package in evidence_items:
        source_packages = [
            package.get("long_video_source"), package.get("short_video_source")
        ] if isinstance(package, dict) else []
        for source in source_packages:
            if not isinstance(source, dict):
                continue
            segments = source.get("segments")
            if not isinstance(segments, list):
                continue
            for segment in segments:
                if isinstance(segment, dict):
                    speaker = str(segment.get("speaker", "")).strip()
                    if speaker:
                        speakers.add(speaker)
    try:
        # Character-specific mappings improve dialogue, but are optional: the
        # pipeline has a verified default VieNeu voice for every unmapped speaker.
        # A supplied non-empty map remains strict so typos never silently change voices.
        mapping = _json_object(speaker_map_raw, "speaker map") if speaker_map_raw.strip() else {}
        normalized_keys = {str(key).strip() for key in mapping}
        missing = sorted(speakers - normalized_keys) if mapping else []
        invalid = [
            key for key, value in mapping.items()
            if not str(key).strip() or not isinstance(value, str) or not value.strip()
        ]
        if missing:
            raise ValueError("missing character voice mappings: " + ", ".join(missing))
        if invalid:
            raise ValueError("speaker map contains blank keys or voice names")
        if not mapping:
            print("Speaker map absent; all speakers will use the configured default VieNeu voice.")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        ready = False
        reasons.append(f"speaker map: {exc}")

    # Human approval is optional for unattended runs. If supplied, validate it strictly;
    # otherwise the pipeline applies its deterministic automated gate after script generation.
    if editorial_approval_raw.strip():
        try:
            approval = _json_object(editorial_approval_raw, "editorial approval")
            if approval.get("decision") != "approved":
                raise ValueError("explicit editorial approval decision is missing")
            if not str(approval.get("reviewer", "")).strip():
                raise ValueError("reviewer is missing")
            if not re.fullmatch(r"[0-9a-fA-F]{64}", str(approval.get("script_sha256", "")).strip()):
                raise ValueError("script_sha256 must be a 64-character SHA-256 hex digest")
            approved_formats = approval.get("approved_formats")
            if not isinstance(approved_formats, list) or not {"long", "short"}.issubset(set(approved_formats)):
                raise ValueError("both long and short must be explicitly approved")
            approval_title = str(approval.get("matched_trend_title", "")).strip()
            if not approval_title:
                raise ValueError("matched_trend_title is missing")
            evidence_titles = {
                str(item.get("matched_trend_title", "")).strip().casefold()
                for item in evidence_items if str(item.get("matched_trend_title", "")).strip()
            }
            if evidence_titles and approval_title.casefold() not in evidence_titles:
                raise ValueError("editorial approval trend does not match any supplied source evidence package")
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
            _json_value(raw, raw_name)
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
    source_evidence_raw = _load_input(
        "BQI_SOURCE_EVIDENCE_JSON", "BQI_SOURCE_EVIDENCE_PATH",
        "input/source_evidence.json", fallback_on_invalid_json_object=True,
    )
    editorial_approval_raw = _load_input(
        "BQI_EDITORIAL_APPROVAL_JSON", "BQI_EDITORIAL_APPROVAL_PATH",
        "input/editorial_approval.json", fallback_on_invalid_json_object=True,
    )
    speaker_map_raw = _load_input(
        "BQI_TTS_SPEAKER_MAP_JSON", "BQI_TTS_SPEAKER_MAP_PATH",
        "input/speaker_voice_map.json", fallback_on_invalid_json_object=True,
    )
    ready, reasons = validate_production_inputs(
        source_evidence_raw, editorial_approval_raw, speaker_map_raw,
        source_evidence_valid=os.environ.get("SOURCE_EVIDENCE_VALID") == "true",
    )
    # Persist the validated map (or an empty map for the default-voice fallback).
    # Later production steps read this file, never the possibly malformed secret.
    if ready:
        mapping = _json_object(speaker_map_raw, "speaker map") if speaker_map_raw.strip() else {}
        speaker_map_path = os.environ.get("BQI_TTS_SPEAKER_MAP_PATH", "input/speaker_voice_map.json")
        import os.path
        os.makedirs(os.path.dirname(speaker_map_path) or ".", exist_ok=True)
        with open(speaker_map_path, "w", encoding="utf-8") as handle:
            json.dump(mapping, handle, ensure_ascii=False)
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
