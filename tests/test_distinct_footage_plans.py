import json
import tempfile
import unittest
from pathlib import Path

from scripts.verify_distinct_footage_plans import verify_distinct_sources


class DistinctFootagePlanTests(unittest.TestCase):
    def _plan(self, root, name, digest):
        path = root / name
        path.write_text(json.dumps({"segments": [{"sha256": digest}]}), encoding="utf-8")
        return path

    def test_accepts_disjoint_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            long = self._plan(root, "long.json", "a" * 64)
            short = self._plan(root, "short.json", "b" * 64)
            verify_distinct_sources(long, short)

    def test_rejects_reused_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            long = self._plan(root, "long.json", "a" * 64)
            short = self._plan(root, "short.json", "a" * 64)
            with self.assertRaisesRegex(ValueError, "reuse"):
                verify_distinct_sources(long, short)


if __name__ == "__main__":
    unittest.main()
