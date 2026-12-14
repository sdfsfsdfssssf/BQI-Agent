from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


class DraftTranslationError(RuntimeError):
    pass


def _translator():
    try:
        from argostranslate import translate
        engine = translate.get_translation_from_codes("zh", "vi")
    except Exception as exc:
        raise DraftTranslationError(
            "Không khởi tạo được Argos zh→vi. Hãy cài requirements-translation.txt "
            "và chạy scripts/install_translation_model.py."
        ) from exc
    if engine is None:
        raise DraftTranslationError(
            "Không tìm thấy route Argos zh→vi. Hãy chạy scripts/install_translation_model.py."
        )
    return engine


def _stamp(seconds: float) -> str:
    millis = max(0, round(seconds * 1000))
    hours, remainder = divmod(millis, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, ms = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def translate_asr_file(source: Path, output_dir: Path, translator: Any | None = None) -> dict[str, Any]:
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DraftTranslationError(f"Không đọc được ASR JSON {source}: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("segments"), list):
        raise DraftTranslationError(f"ASR JSON không có danh sách segments hợp lệ: {source}")
    segments = payload["segments"]
    if not segments:
        raise DraftTranslationError(f"Không có đoạn thoại để dịch: {source}")
    engine = translator or _translator()
    translated_rows = []
    for index, row in enumerate(segments, start=1):
        if not isinstance(row, dict):
            raise DraftTranslationError(f"Segment {index} không phải object.")
        text_zh = str(row.get("text_zh") or "").strip()
        if not text_zh:
            continue
        try:
            text_vi = str(engine.translate(text_zh) or "").strip()
        except Exception as exc:
            raise DraftTranslationError(f"Dịch segment {index} thất bại: {exc}") from exc
        if not text_vi:
            raise DraftTranslationError(f"Argos trả về bản dịch rỗng ở segment {index}.")
        start, end = float(row.get("start", 0)), float(row.get("end", 0))
        if start < 0 or end <= start:
            raise DraftTranslationError(f"Timestamp không hợp lệ ở segment {index}.")
        translated_rows.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "text_zh": text_zh,
            "text_vi": text_vi,
            "translation_status": "machine_translated_pending_human_review",
            "visual_description": None,
            "speaker": None,
        })
    if not translated_rows:
        raise DraftTranslationError(f"Không có câu tiếng Trung hợp lệ trong {source}.")
    output_dir.mkdir(parents=True, exist_ok=True)
    result = {
        "source_file": payload.get("source_file", source.name),
        "source_language": payload.get("language", "zh"),
        "target_language": "vi",
        "translation_engine": "Argos Translate local zh→vi",
        "translation_status": "machine_translated_pending_human_review",
        "human_review_required": True,
        "visual_alignment_status": "not_reviewed",
        "speaker_identification_status": "not_reviewed",
        "segments": translated_rows,
        "notice": (
            "Bản dịch máy dùng để tạo bản nháp. Cần người rà soát ngữ nghĩa, tên riêng, "
            "vai thoại và đối chiếu từng câu với hình ảnh trước khi dựng/phát hành."
        ),
    }
    stem = source.name.removesuffix(".transcript.zh.json")
    json_path = output_dir / f"{stem}.bilingual.zh-vi.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    srt_lines = []
    for index, row in enumerate(translated_rows, start=1):
        srt_lines.extend([
            str(index),
            f"{_stamp(row['start'])} --> {_stamp(row['end'])}",
            row["text_vi"],
            "",
        ])
    srt_path = output_dir / f"{stem}.vi.machine-draft.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    return {
        "source": source.name,
        "segments": len(translated_rows),
        "json": str(json_path),
        "srt": str(srt_path),
        "status": result["translation_status"],
    }


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "source-intake/transcripts")
    output_dir = Path(sys.argv[2] if len(sys.argv) > 2 else "source-intake/translations")
    files = sorted(root.glob("*.transcript.zh.json"))
    if not files:
        raise SystemExit(f"Không tìm thấy *.transcript.zh.json trong {root}.")
    reports = [translate_asr_file(path, output_dir) for path in files]
    print(json.dumps({"translation": "machine_draft", "files": reports}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
