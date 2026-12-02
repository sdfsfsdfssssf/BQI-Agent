import json
import tempfile
import unittest
from pathlib import Path
from scripts.publish_daily import publish_daily

class PublishDailyTests(unittest.TestCase):
    def test_blocked_release_is_skipped_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "release-readiness.json").write_text(json.dumps({"publish_private_ready": False}))
            result = publish_daily(root, {})
            self.assertEqual(result["status"], "skipped")

if __name__ == "__main__":
    unittest.main()
