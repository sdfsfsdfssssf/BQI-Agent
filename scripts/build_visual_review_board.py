from __future__ import annotations

import argparse
import html
import json
import subprocess
from pathlib import Path
from typing import Any


def choose_segments(segments: list[dict[str, Any]], max_frames: int = 36) -> list[dict[str, Any]]:
    valid = [s for s in segments if isinstance(s, dict) and float(s.get("end", 0)) > float(s.get("start", 0))]
    if len(valid) <= max_frames:
        return valid
    if max_frames <= 1:
        return [valid[0]]
    indices = [round(i * (len(valid) - 1) / (max_frames - 1)) for i in range(max_frames)]
    return [valid[i] for i in indices]


def video_duration(video: Path) -> float:
    result = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video)
    ], check=True, capture_output=True, text=True)
    return max(0.1, float(result.stdout.strip()))


def build_board(video: Path, transcript: Path, output_root: Path, translated: Path | None = None,
                max_frames: int = 36) -> dict[str, Any]:
    data = json.loads(transcript.read_text(encoding="utf-8"))
    segments = data.get("segments")
    if not isinstance(segments, list):
        segments = []
    vi_by_time = {}
    translation_status = "not_available"
    if translated and translated.exists():
        translated_data = json.loads(translated.read_text(encoding="utf-8"))
        translation_status = translated_data.get("translation_status", "unknown")
        for row in translated_data.get("segments", []):
            vi_by_time[(round(float(row.get("start", 0)), 2), round(float(row.get("end", 0)), 2))] = row.get("text_vi", "")

    selected = choose_segments(segments, max_frames)
    visual_only = not selected
    duration = video_duration(video)
    if visual_only:
        count = max(1, min(max_frames, int(duration // 10) + 1))
        selected = []
        for index in range(count):
            midpoint = min(max(0.05, duration - 0.05), (index + 0.5) * duration / count)
            selected.append({"start": max(0.0, midpoint - 0.5), "end": min(duration, midpoint + 0.5),
                             "text_zh": "", "visual_only": True})

    out = output_root / video.stem
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, seg in enumerate(selected, 1):
        start, end = float(seg["start"]), float(seg["end"])
        midpoint = (start + end) / 2
        frame_name = f"frame-{index:03d}-{midpoint:.2f}.jpg"
        frame_path = frames_dir / frame_name
        command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss",
                   f"{midpoint:.3f}", "-i", str(video), "-frames:v", "1", "-vf",
                   "scale=640:-1", str(frame_path)]
        subprocess.run(command, check=True, capture_output=True, text=True)
        vi = vi_by_time.get((round(start, 2), round(end, 2)), "")
        rows.append({
            "index": index, "start": start, "end": end,
            "text_zh": str(seg.get("text_zh", "")), "text_vi": str(vi),
            "translation_status": translation_status if vi else "not_available",
            "speaker": None, "visual_description": None,
            "frame": f"frames/{frame_name}",
            "review_status": "visual_only_no_speech_detected" if visual_only else "needs_human_visual_and_speaker_review",
        })
    payload = {
        "source_video": video.name, "transcript": transcript.name,
        "sampled_segments": len(rows), "total_transcript_segments": len(segments),
        "translation_status": translation_status, "visual_only": visual_only,
        "human_review_required": True, "segments": rows,
    }
    (out / "visual-review.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    cards = []
    for row in rows:
        cards.append(
            '<article class="item">'
            f'<img loading="lazy" src="{html.escape(row["frame"], quote=True)}" alt="Frame {row["index"]}">'
            f'<div><b>#{row["index"]} · {row["start"]:.2f}s–{row["end"]:.2f}s</b>'
            f'<p class="zh">{html.escape(row["text_zh"] or "Không phát hiện lời thoại")}</p>'
            f'<p class="vi">{html.escape(row["text_vi"] or "Chưa có bản dịch")}</p>'
            '<p class="todo">Người nói: chưa xác định · Mô tả cảnh: cần rà soát</p></div></article>'
        )
    notice = "Không phát hiện lời thoại; chỉ lấy mẫu hình ảnh, không tự tạo lời thoại." if visual_only else "Cần người rà soát độ khớp hình–lời và người nói."
    page = (
        '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>BQI Visual Review</title><style>body{font:16px system-ui;max-width:1100px;margin:24px auto;padding:0 16px;background:#111;color:#eee}'
        '.item{display:grid;grid-template-columns:minmax(180px,32%) 1fr;gap:16px;padding:14px 0;border-bottom:1px solid #444}'
        'img{width:100%;height:auto;align-self:start}.zh{color:#ddd}.vi{color:#9ee7b0}.todo{color:#f4c879;font-size:13px}'
        '@media(max-width:650px){.item{grid-template-columns:1fr}}</style><h1>BQI · Bảng rà soát hình–lời</h1>'
        f'<p>Nguồn: {html.escape(video.name)} · {len(rows)} mẫu trên {len(segments)} đoạn. {html.escape(notice)}</p>'
        + ''.join(cards) + '</html>'
    )
    (out / "index.html").write_text(page, encoding="utf-8")
    return {"video": video.name, "samples": len(rows), "total_segments": len(segments),
            "visual_only": visual_only, "board": str(out / "index.html")}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default="source-intake")
    parser.add_argument("--max-frames", type=int, default=36)
    args = parser.parse_args()
    root = Path(args.root)
    transcripts = root / "transcripts"
    translations = root / "translations"
    output = root / "visual-review"
    reports = []
    for transcript in sorted(transcripts.glob("*.transcript.zh.json")):
        stem = transcript.name.removesuffix(".transcript.zh.json")
        video = root / f"{stem}.mp4"
        if video.exists():
            translated = translations / f"{stem}.bilingual.zh-vi.json"
            reports.append(build_board(video, transcript, output, translated if translated.exists() else None, args.max_frames))
    if not reports:
        raise SystemExit("No matching MP4 and ASR transcript pairs found.")
    print(json.dumps({"visual_review_boards": reports}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
