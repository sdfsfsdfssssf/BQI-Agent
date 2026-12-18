import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.transcribe_source_intake import diarize_segments, transcribe_video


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

    def test_optional_diarization_maps_audio_speakers_without_claiming_visual_identity(self):
        class Turn:
            def __init__(self, start, end):
                self.start, self.end = start, end

        class Annotation:
            def itertracks(self, yield_label=False):
                yield Turn(0.0, 1.0), None, "voice-A"
                yield Turn(1.0, 2.0), None, "voice-B"

        class FakePipeline:
            def __call__(self, _path):
                return types.SimpleNamespace(speaker_diarization=Annotation())

        rows = [
            {"start": 0.1, "end": 0.8, "text_zh": "你好"},
            {"start": 1.1, "end": 1.9, "text_zh": "再见"},
            {"start": 3.0, "end": 3.5, "text_zh": "嗯"},
        ]
        report = diarize_segments(Path("clip.mp4"), rows, pipeline=FakePipeline())
        self.assertEqual(rows[0]["speaker"], "SPEAKER_00")
        self.assertEqual(rows[1]["speaker"], "SPEAKER_01")
        self.assertIsNone(rows[2]["speaker"])
        self.assertEqual(report["speakers_detected"], 2)
        self.assertIn("visual_identity_review", report["status"])

    def test_diarization_requires_token_when_pipeline_is_not_injected(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "HF_TOKEN"):
                diarize_segments(Path("clip.mp4"), [{"start": 0, "end": 1}])


if __name__ == "__main__":
    unittest.main()
