import unittest

from bqi_agent.source_dedupe import filter_reusable_source_ideas


class SourceDedupeTests(unittest.TestCase):
    def setUp(self):
        self.idea = {"source_url": "https://www.bilibili.com/video/BV123/"}

    def test_excludes_source_after_both_formats_uploaded(self):
        ledger = {"entries": [
            {"source_url": "https://www.bilibili.com/video/BV123", "format": "long", "status": "uploaded"},
            {"source_url": "https://www.bilibili.com/video/BV123/", "format": "short", "status": "uploaded"},
        ]}
        ideas, stats = filter_reusable_source_ideas([self.idea], ledger)
        self.assertEqual(ideas, [])
        self.assertEqual(stats["excluded_completed"], 1)

    def test_keeps_source_if_only_one_format_uploaded(self):
        ledger = {"entries": [
            {"source_url": "https://www.bilibili.com/video/BV123", "format": "long", "status": "uploaded"},
        ]}
        ideas, stats = filter_reusable_source_ideas([self.idea], ledger)
        self.assertEqual(ideas, [self.idea])
        self.assertEqual(stats["excluded_completed"], 0)

    def test_blocks_source_with_uncertain_upload(self):
        ledger = {"entries": [
            {"source_url": "https://www.bilibili.com/video/BV123", "format": "short", "status": "reconciliation_required"},
        ]}
        ideas, stats = filter_reusable_source_ideas([self.idea], ledger)
        self.assertEqual(ideas, [])
        self.assertEqual(stats["excluded_uncertain"], 1)

    def test_normalizes_host_case_and_trailing_slash(self):
        ledger = {"entries": [
            {"source_url": "https://WWW.BILIBILI.COM/video/BV123/", "format": "long", "status": "uploaded"},
            {"source_url": "https://www.bilibili.com/video/BV123", "format": "short", "status": "uploaded"},
        ]}
        ideas, _ = filter_reusable_source_ideas([self.idea], ledger)
        self.assertEqual(ideas, [])

    def test_ignores_other_source(self):
        ledger = {"entries": [
            {"source_url": "https://www.bilibili.com/video/OTHER", "format": "long", "status": "uploaded"},
            {"source_url": "https://www.bilibili.com/video/OTHER", "format": "short", "status": "uploaded"},
        ]}
        ideas, _ = filter_reusable_source_ideas([self.idea], ledger)
        self.assertEqual(ideas, [self.idea])


if __name__ == "__main__":
    unittest.main()
