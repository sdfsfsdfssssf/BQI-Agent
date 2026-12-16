import tempfile
import unittest
from pathlib import Path

from bqi_agent.source_subtitles import _allowed_public_url, parse_vtt


class PublicSubtitleTests(unittest.TestCase):
    def test_only_supported_https_video_hosts(self):
        self.assertTrue(_allowed_public_url("https://www.douyin.com/video/1234567890"))
        self.assertTrue(_allowed_public_url("https://v.douyin.com/abc123/"))
        self.assertTrue(_allowed_public_url("https://m.douyin.com/share/video/1234567890"))
        self.assertTrue(_allowed_public_url("https://jingxuan.douyin.com/m/video/1234567890"))
        self.assertFalse(_allowed_public_url("https://douyin.com.attacker.example/video/1234567890"))
        self.assertFalse(_allowed_public_url("https://www.douyin.com:8443/video/1234567890"))
        self.assertFalse(_allowed_public_url("https://www.douyin.com/video/1234567890#fragment"))
        self.assertFalse(_allowed_public_url("http://www.douyin.com/video/1234567890"))
        self.assertFalse(_allowed_public_url("https://www.bilibili.com/video/BV123"))
        self.assertFalse(_allowed_public_url("https://www.youtube.com/watch?v=abc"))
        self.assertFalse(_allowed_public_url("https://example.org/video"))

    def test_parse_public_vtt_cues(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "captions.zh-Hans.vtt")
            path.write_text(
                "WEBVTT\n\n00:00:01.000 --> 00:00:02.500\n你好，世界\n\n"
                "00:00:02.500 --> 00:00:04.000\n第二段\n",
                encoding="utf-8",
            )
            result = parse_vtt(path, "zh-Hans")
        self.assertEqual(result["status"], "public_subtitles_retrieved")
        self.assertEqual(result["cue_count"], 2)
        self.assertEqual(result["tracks"][0]["cues"][0]["text"], "你好，世界")
        self.assertEqual(result["tracks"][0]["cues"][1]["start"], 2.5)


if __name__ == "__main__":
    unittest.main()
