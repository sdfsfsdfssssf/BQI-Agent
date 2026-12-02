from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        os.environ.get("BQI_FONT_PATH", ""),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
    words = re.sub(r"\s+", " ", text).split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if current and draw.textlength(trial, font=font) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def render_scene_card(title: str, body: str, output_path: str | Path, video_format: str = "long") -> Path:
    """Create an original text-led visual card; no third-party footage or images are used."""
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be 'long' or 'short'")
    width, height = (1080, 1920) if video_format == "short" else (1920, 1080)
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = (int(12 + 14 * ratio), int(18 + 10 * ratio), int(38 + 28 * ratio))
        for x in range(width):
            pixels[x, y] = (min(255, color[0] + int(5 * x / width)),
                            min(255, color[1] + int(8 * x / width)),
                            min(255, color[2] + int(16 * x / width)))
    draw = ImageDraw.Draw(image)
    margin = int(width * 0.09)
    accent = (255, 190, 90)
    draw.rounded_rectangle((margin, int(height * .13), margin + 18, int(height * .28)),
                           radius=9, fill=accent)
    small = _font(max(22, int(width * .022)))
    heading = _font(max(42, int(width * .055)))
    body_font = _font(max(28, int(width * .032)))
    draw.text((margin + 42, int(height * .14)), "CHUYỆN SAU 0 GIỜ", font=small, fill=(205, 216, 235))
    title_lines = _wrap(draw, title, heading, width - margin * 2)
    y = int(height * .34)
    for line in title_lines[:4]:
        draw.text((margin, y), line, font=heading, fill=(255, 255, 255), stroke_width=1, stroke_fill=(20, 25, 45))
        y += int(heading.size * 1.25)
    y += int(height * .05)
    for line in _wrap(draw, body, body_font, width - margin * 2)[:7]:
        draw.text((margin, y), line, font=body_font, fill=(205, 216, 235))
        y += int(body_font.size * 1.55)
    footer_y = height - int(height * .12)
    draw.line((margin, footer_y, width - margin, footer_y), fill=(75, 91, 125), width=2)
    draw.text((margin, footer_y + 22), "NỘI DUNG HƯ CẤU • HÌNH ẢNH MINH HỌA TỰ TẠO",
              font=_font(max(16, int(width * .014))), fill=(145, 160, 188))
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)
    return path


def create_visual_package(plan_path: str | Path, rank: int, video_format: str,
                          output_root: str | Path = "output") -> list[Path]:
    if rank < 1:
        raise ValueError("rank must be >= 1")
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    ideas = plan.get("ideas", [])
    if rank > len(ideas):
        raise ValueError(f"rank {rank} not found; plan contains {len(ideas)} ideas")
    idea = ideas[rank - 1]
    scripts = idea.get("scripts", {})
    script = scripts.get("long_video" if video_format == "long" else "short_video")
    if not script:
        raise ValueError(f"No {video_format} script found")
    beats = script.get("sections") if video_format == "long" else script.get("beats")
    if not beats:
        raise ValueError("Script has no sections or beats")
    folder = Path(output_root) / "production" / f"idea-{rank:02d}-{video_format}" / "visuals"
    paths = []
    for index, beat in enumerate(beats, start=1):
        body = beat.get("narration") or beat.get("dialogue") or beat.get("visual") or ""
        title = f"{beat.get('name', 'Cảnh')}  •  {beat.get('time', '')}"
        paths.append(render_scene_card(title, body, folder / f"scene-{index:02d}.png", video_format))
    manifest_path = folder.parent / "visuals-manifest.json"
    manifest_path.write_text(json.dumps({
        "topic": idea.get("trend_title"),
        "format": video_format,
        "asset_origin": "original_generated_text_cards",
        "third_party_media_used": False,
        "scene_count": len(paths),
        "files": [str(p) for p in paths],
        "status": "visual_cards_created_preview_only_not_publishable",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths
