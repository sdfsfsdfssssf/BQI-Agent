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


def _fit_lines(draw: ImageDraw.ImageDraw, text: str, font: Any,
               max_width: int, max_lines: int) -> list[str]:
    """Wrap and truncate copy so no text is drawn outside its safe layout area."""
    lines = _wrap(draw, text, font, max_width)
    if len(lines) <= max_lines:
        return lines
    lines = lines[:max_lines]
    last = lines[-1]
    while last and draw.textlength(last + "…", font=font) > max_width:
        last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
    lines[-1] = (last.rstrip() + "…") if last else "…"
    return lines


def _draw_character(draw: ImageDraw.ImageDraw, cx: int, ground: int, scale: int,
                    shirt: tuple[int, int, int], hair: tuple[int, int, int],
                    name: str, expression: str = "smile") -> None:
    head_r = int(scale * 0.15)
    head_y = ground - int(scale * 0.78)
    body_w = int(scale * 0.34)
    body_top = ground - int(scale * 0.60)
    body_bottom = ground - int(scale * 0.18)
    leg_w = max(5, int(scale * 0.045))
    skin = (235, 190, 155)
    outline = (10, 15, 30)
    draw.rounded_rectangle((cx - body_w // 2, body_top, cx + body_w // 2, body_bottom),
                           radius=int(scale * .07), fill=shirt, outline=outline,
                           width=max(2, int(scale * .012)))
    # Arms and legs
    draw.line((cx - body_w // 2, body_top + int(scale * .08),
               cx - int(scale * .30), body_top + int(scale * .28)),
              fill=skin, width=max(7, int(scale * .07)))
    draw.line((cx + body_w // 2, body_top + int(scale * .08),
               cx + int(scale * .30), body_top + int(scale * .28)),
              fill=skin, width=max(7, int(scale * .07)))
    draw.line((cx - int(scale * .09), body_bottom,
               cx - int(scale * .12), ground - int(scale * .02)),
              fill=(42, 49, 69), width=leg_w)
    draw.line((cx + int(scale * .09), body_bottom,
               cx + int(scale * .12), ground - int(scale * .02)),
              fill=(42, 49, 69), width=leg_w)
    draw.ellipse((cx - head_r, head_y - head_r, cx + head_r, head_y + head_r),
                 fill=skin, outline=outline, width=max(2, int(scale * .012)))
    # Hair cap and fringe
    draw.pieslice((cx - head_r, head_y - head_r - 3, cx + head_r, head_y + head_r // 2),
                  180, 360, fill=hair, outline=hair)
    draw.ellipse((cx - int(head_r * .55), head_y - int(head_r * .12),
                  cx - int(head_r * .30), head_y + int(head_r * .12)), fill=outline)
    draw.ellipse((cx + int(head_r * .30), head_y - int(head_r * .12),
                  cx + int(head_r * .55), head_y + int(head_r * .12)), fill=outline)
    if expression == "surprised":
        draw.ellipse((cx - int(head_r * .20), head_y + int(head_r * .30),
                      cx + int(head_r * .20), head_y + int(head_r * .62)),
                     outline=(90, 35, 45), width=max(2, int(scale * .018)))
    else:
        draw.arc((cx - int(head_r * .30), head_y + int(head_r * .18),
                  cx + int(head_r * .30), head_y + int(head_r * .62)),
                 5, 175, fill=(105, 40, 50), width=max(2, int(scale * .018)))
    label_font = _font(max(12, int(scale * .065)))
    label = name.upper()
    bbox = draw.textbbox((0, 0), label, font=label_font)
    label_w = bbox[2] - bbox[0]
    label_y = ground + int(scale * .015)
    draw.rounded_rectangle((cx - label_w // 2 - 12, label_y,
                            cx + label_w // 2 + 12, label_y + int(scale * .10)),
                           radius=8, fill=(14, 22, 43), outline=(85, 104, 145), width=2)
    draw.text((cx - label_w // 2, label_y + 2), label, font=label_font, fill=(235, 240, 250))


def _draw_story_stage(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
                      scene_index: int, scene_title: str) -> None:
    left, top, right, bottom = box
    width, height = right - left, bottom - top
    draw.rounded_rectangle(box, radius=max(18, int(width * .025)),
                           fill=(21, 31, 58), outline=(67, 84, 122), width=3)
    # Spotlight and floor
    draw.ellipse((left + int(width * .12), top + int(height * .02),
                  right - int(width * .12), top + int(height * .75)),
                 fill=(31, 45, 77))
    ground = bottom - int(height * .18)
    draw.line((left + int(width * .06), ground, right - int(width * .06), ground),
              fill=(103, 121, 158), width=3)
    scale = int(min(height * .78, width * .24))
    centers = [left + int(width * .28), left + int(width * .50), left + int(width * .72)]
    people = [
        ((75, 135, 205), (38, 31, 30), "NAM"),
        ((205, 95, 135), (40, 28, 27), "VY"),
        ((80, 165, 130), (32, 27, 25), "BAO"),
    ]
    expression = "surprised" if any(x in scene_title.casefold() for x in ("twist", "cao trào", "punchline")) else "smile"
    for cx, (shirt, hair, name) in zip(centers, people):
        _draw_character(draw, cx, ground, scale, shirt, hair, name, expression)
    # Recurring camera prop, plus a scene-specific prop
    cam_x, cam_y = left + int(width * .08), top + int(height * .28)
    cam_w, cam_h = int(width * .13), int(height * .13)
    draw.rounded_rectangle((cam_x, cam_y, cam_x + cam_w, cam_y + cam_h),
                           radius=10, fill=(42, 54, 78), outline=(180, 194, 220), width=3)
    draw.ellipse((cam_x + int(cam_w * .28), cam_y + int(cam_h * .18),
                  cam_x + int(cam_w * .72), cam_y + int(cam_h * .82)),
                 outline=(255, 190, 90), width=max(3, int(width * .008)))
    draw.line((cam_x + cam_w // 2, cam_y + cam_h, cam_x + cam_w // 2, ground),
              fill=(150, 165, 195), width=4)
    if scene_index % 3 == 1:
        # A playful broom/prop silhouette
        px, py = right - int(width * .13), top + int(height * .20)
        draw.line((px, py, px - int(width * .04), ground - int(height * .05)),
                  fill=(205, 165, 105), width=max(5, int(width * .014)))
        draw.polygon([(px - int(width * .09), ground - int(height * .06)),
                      (px + int(width * .01), ground - int(height * .06)),
                      (px - int(width * .02), ground + int(height * .02))],
                     fill=(230, 185, 100))
    else:
        # A speech bubble marks the comic beat.
        bx, by = right - int(width * .23), top + int(height * .16)
        radius = int(min(width, height) * .075)
        draw.ellipse((bx - radius, by - radius, bx + radius, by + radius),
                     fill=(255, 190, 90), outline=(255, 230, 175), width=3)
        bubble_font = _font(max(18, int(radius * .95)))
        symbol = "!" if scene_index % 2 else "?"
        draw.text((bx - int(radius * .25), by - int(radius * .70)), symbol,
                  font=bubble_font, fill=(26, 34, 55))


def render_scene_card(title: str, body: str, output_path: str | Path,
                      video_format: str = "long", scene_index: int = 0) -> Path:
    """Create original illustrated scene cards; no third-party footage or images are used."""
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be 'long' or 'short'")
    width, height = (1080, 1920) if video_format == "short" else (1920, 1080)
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = (int(12 + 14 * ratio), int(18 + 10 * ratio), int(38 + 28 * ratio))
        draw.line((0, y, width, y), fill=(color[0] + 3, color[1] + 5, color[2] + 10))
    margin = int(width * 0.09)
    accent = (255, 190, 90)
    draw.rounded_rectangle((margin, int(height * .13), margin + 18, int(height * .28)),
                           radius=9, fill=accent)
    small = _font(max(20, int(width * .018)))
    draw.text((margin + 42, int(height * .14)), "CHUYỆN SAU 0 GIỜ",
              font=small, fill=(205, 216, 235))

    if video_format == "short":
        heading = _font(max(42, int(width * .048)))
        body_font = _font(max(30, int(width * .035)))
        text_width = width - margin * 2
        title_y = int(height * .29)
        body_start = int(height * .42)
        stage_box = (margin, int(height * .70), width - margin, int(height * .91))
        max_body_lines = 6
        max_title_lines = 2
    else:
        heading = _font(max(48, int(width * .038)))
        body_font = _font(max(28, int(width * .021)))
        text_width = int(width * .50)
        title_y = int(height * .30)
        body_start = int(height * .48)
        stage_box = (int(width * .60), int(height * .24), width - margin, int(height * .88))
        max_body_lines = 7
        max_title_lines = 2

    title_lines = _fit_lines(draw, title, heading, text_width, max_title_lines)
    y = title_y
    for line in title_lines:
        draw.text((margin, y), line, font=heading, fill=(255, 255, 255),
                  stroke_width=1, stroke_fill=(20, 25, 45))
        y += int(heading.size * 1.12)
    y = max(body_start, y + int(height * .012))
    body_lines = _fit_lines(draw, body, body_font, text_width, max_body_lines)
    line_height = int(body_font.size * 1.30)
    for line in body_lines:
        draw.text((margin, y), line, font=body_font, fill=(205, 216, 235))
        y += line_height

    _draw_story_stage(draw, stage_box, scene_index, title)
    footer_y = height - int(height * .08)
    draw.line((margin, footer_y, width - margin, footer_y), fill=(75, 91, 125), width=2)
    draw.text((margin, footer_y + 12), "NỘI DUNG HƯ CẤU • HÌNH ẢNH MINH HỌA TỰ TẠO",
              font=_font(max(16, int(width * .014))), fill=(145, 160, 188))
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)
    return path


def create_visual_package(plan_path: str | Path, rank: int, video_format: str,
                          output_root: str | Path = "output") -> list[Path]:
    if rank < 1:
        raise ValueError("rank must be >= 1")
    if video_format not in {"long", "short"}:
        raise ValueError("video_format must be 'long' or 'short'")
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    ideas = plan.get("ideas", [])
    idea = next((item for item in ideas if int(item.get("rank", 0)) == rank), None)
    if idea is None:
        raise ValueError(f"rank {rank} not found; plan contains {len(ideas)} ideas")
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
        paths.append(render_scene_card(title, body, folder / f"scene-{index:02d}.png",
                                       video_format, scene_index=index))
    manifest_path = folder.parent / "visuals-manifest.json"
    manifest_path.write_text(json.dumps({
        "topic": idea.get("trend_title"),
        "format": video_format,
        "asset_origin": "original_vector_illustrated_scene_cards",
        "third_party_media_used": False,
        "scene_count": len(paths),
        "files": [str(p) for p in paths],
        "status": "original_illustrated_preview_only_not_publishable",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths
