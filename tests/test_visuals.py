from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from bqi_agent.visuals import _fit_lines, create_visual_package, render_scene_card


class VisualTests(unittest.TestCase):
    def test_long_copy_is_truncated_to_safe_line_count(self):
        image = Image.new("RGB", (1920, 1080))
        draw = __import__("PIL.ImageDraw", fromlist=["ImageDraw"]).Draw(image)
        font = __import__("PIL.ImageFont", fromlist=["ImageFont"]).load_default()
        lines = _fit_lines(draw, "Một câu chuyện rất dài " * 80, font, 320, 3)
        self.assertLessEqual(len(lines), 3)
        self.assertTrue(lines[-1].endswith("…"))

    def test_render_landscape_and_vertical_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            landscape = render_scene_card("Cảnh mở đầu", "Một câu chuyện vui", Path(tmp) / "wide.png", "long")
            vertical = render_scene_card("Cú twist", "Không ai ngờ tới", Path(tmp) / "tall.png", "short")
            with Image.open(landscape) as image:
                self.assertEqual(image.size, (1920, 1080))
            with Image.open(vertical) as image:
                self.assertEqual(image.size, (1080, 1920))

    def test_create_package_from_plan(self):
        plan = {"ideas": [{
            "rank": 1,
            "trend_title": "Tình huống hài",
            "scripts": {"short_video": {"beats": [
                {"time": "00:00-00:03", "name": "Hook", "dialogue": "Bạn nghĩ sao?", "visual": "Cảnh mở"}
            ]}}
        }]}
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "plan.json"
            source.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            paths = create_visual_package(source, 1, "short", Path(tmp) / "out")
            self.assertEqual(len(paths), 1)
            manifest = Path(tmp) / "out/production/idea-01-short/visuals-manifest.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertFalse(data["third_party_media_used"])
            self.assertEqual(data["status"], "original_illustrated_preview_only_not_publishable")


if __name__ == "__main__":
    unittest.main()
