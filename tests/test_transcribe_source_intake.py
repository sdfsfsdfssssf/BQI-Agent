import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.transcribe_source_intake import transcribe_video


class TranscribeSourceIntakeTests(unittest.TestCase):
    def test_writes_chinese_asr_draft_without_fabricating_translation(self):
        class Info:
            language = "zh"
            language_probability = 0.99

        class Model:
            def __init__(self, *args, **kwargs):
                pass

            def transcribe(self, *args, **kwargs):
                return iter([
                    types.SimpleNamespace(start=0.0, end=1.25, text="你好，欢迎观看。"),
                    types.SimpleNamespace(start=1.5, end=2.0, text=""),
                ]), Info()

        fake_module = types.SimpleNamespace(WhisperModel=Model)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "clip.mp4"
            video.write_bytes(b"test")
            with patch.dict(sys.modules, {"faster_whisper": fake_module}):
                report = transcribe_video(video, root / "transcripts", "base")
            payload = json.loads((root / "transcripts/clip.transcript.zh.json").read_text(encoding="utf-8"))
            srt = (root / "transcripts/clip.transcript.zh.srt").read_text(encoding="utf-8")
        self.assertEqual(report["segments"], 1)
        self.assertEqual(payload["segments"][0]["text_zh"], "你好，欢迎观看。")
        self.assertIsNone(payload["segments"][0]["translation_vi"])
        self.assertIsNone(payload["segments"][0]["speaker"])
        self.assertIn("00:00:00,000 --> 00:00:01,250", srt)
        self.assertIn("Machine ASR draft only", payload["notice"])

if __name__ == "__main__":
    unittest.main()
