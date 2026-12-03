import unittest

from bqi_agent.original_fallback import build_original_trend_scripts


class OriginalFallbackTests(unittest.TestCase):
    def test_builds_long_and_short_original_commentary_from_metadata(self):
        item = {
            "title": "A sample trending headline",
            "url": "https://example.com/story",
            "source": "Example News",
            "collected_at": "2026-12-03T00:00:00+00:00",
        }
        scripts = build_original_trend_scripts(item)
        self.assertEqual(scripts["production_mode"], "original_metadata_commentary")
        self.assertEqual(len(scripts["long_video"]["sections"]), 6)
        self.assertEqual(len(scripts["short_video"]["beats"]), 5)
        self.assertTrue(scripts["long_video"]["approval"]["passed"])
        self.assertEqual(
            scripts["long_video"]["approval"]["approval_method"],
            "original_metadata_commentary_gate",
        )
        self.assertIn("không phải bản dịch video gốc", scripts["long_video"]["sections"][0]["narration"])

    def test_rejects_non_https_source_url(self):
        with self.assertRaises(ValueError):
            build_original_trend_scripts({"title": "Headline", "url": "http://example.com"})


if __name__ == "__main__":
    unittest.main()
