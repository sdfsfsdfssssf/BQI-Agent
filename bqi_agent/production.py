from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any

_TIME_RANGE = re.compile(r"^(\d{2}):(\d{2})[–-](\d{2}):(\d{2})$")


def _timestamp_ms(milliseconds: int) -> str:
    milliseconds = max(0, milliseconds)
    hours, rem = divmod(milliseconds, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _range_seconds(value: str) -> tuple[int, int]:
    match = _TIME_RANGE.match(value.strip())
    if not match:
        raise ValueError(f"Unsupported time range: {value!r}; expected MM:SS–MM:SS")
    sm, ss, em, es = map(int, match.groups())
    start, end = sm * 60 + ss, em * 60 + es
    if end <= start:
        raise ValueError(f"End time must be after start time: {value!r}")
    return start, end


def _caption_chunks(text: str, max_words: int = 9) -> list[str]:
    words = re.sub(r"\s+", " ", text).strip().split()
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]


def script_to_srt(script: dict[str, Any]) -> str:
    entries = script.get("sections") or script.get("beats") or []
    cues = []
    cue_index = 1
    for entry in entries:
        start, end = _range_seconds(entry["time"])
        caption = entry.get("narration") or entry.get("dialogue") or entry.get("name", "")
        chunks = _caption_chunks(str(caption))
        if not chunks:
            continue
        total_ms = (end - start) * 1000
        for index, chunk in enumerate(chunks):
            cue_start = start * 1000 + total_ms * index // len(chunks)
            cue_end = start * 1000 + total_ms * (index + 1) // len(chunks)
            cues.append(
                f"{cue_index}\n{_timestamp_ms(cue_start)} --> {_timestamp_ms(cue_end)}\n{chunk}\n"
            )
            cue_index += 1
    return "\n".join(cues)


def rights_preflight(assets: list[dict[str, Any]]) -> dict[str, Any]:
    issues = []
    if not assets:
        issues.append("Chưa khai báo tài nguyên hình ảnh/âm thanh được phép sử dụng.")
    for index, asset in enumerate(assets, start=1):
        for field, label in (("path", "đường dẫn/tên tệp"), ("source", "nguồn"), ("license", "giấy phép")):
            if not asset.get(field):
                issues.append(f"Tài nguyên {index}: thiếu {label}.")
        if asset.get("permission_verified") is not True:
            issues.append(f"Tài nguyên {index}: chưa xác minh quyền sử dụng.")
    return {"passed": not issues, "assets_checked": len(assets), "issues": issues}


def prepare_production_package(plan: dict[str, Any], output_dir: Path) -> list[Path]:
    """Write subtitle drafts and honest manifests; never download media or publish."""
    folder = output_dir / "production"
    folder.mkdir(parents=True, exist_ok=True)
    created = []
    for idea in plan.get("ideas", []):
        rank = int(idea["rank"])
        for key, label in (("long_video", "long"), ("short_video", "short")):
            script = idea["scripts"][key]
            srt = folder / f"idea-{rank:02d}-{label}.srt"
            srt.write_text(script_to_srt(script), encoding="utf-8")
            created.append(srt)
            manifest = {
                "idea_rank": rank, "trend_title": idea["trend_title"],
                "format": label, "working_title": script["working_title"],
                "script_status": script.get("status", "unknown"),
                "subtitle_file": srt.name,
                "rights_preflight": rights_preflight([]),
                "render_status": "blocked_pending_editorial_approval_and_licensed_assets",
                "voice_status": "not_generated", "publishing_status": "disabled",
                "limitations": [
                    "Phụ đề được chia thành các cue ngắn; vẫn cần biên tập và căn chỉnh theo giọng đọc thực tế.",
                    "Chưa có bản duyệt cuối; quyền sử dụng mọi tài nguyên ngoài ảnh gốc cần xác minh.",
                    "Không tải hoặc tái sử dụng nội dung từ URL nguồn xu hướng."
                ]
            }
            mp = folder / f"idea-{rank:02d}-{label}-manifest.json"
            mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            created.append(mp)
    return created
