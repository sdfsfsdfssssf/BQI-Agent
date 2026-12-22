import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import media_pipeline


class MediaPipelineTests(unittest.TestCase):
    def test_asset_id_rejects_path_traversal(self):
        with self.assertRaisesRegex(ValueError, "invalid_asset_id"):
            media_pipeline.asset_path("../secret", "video")

    def test_asset_path_requires_existing_file_inside_media_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            asset_id = "a" * 24
            (root / (asset_id + ".mp4")).write_bytes(b"not-a-real-video")
            with patch.object(media_pipeline, "MEDIA_ROOT", root):
                self.assertEqual(media_pipeline.asset_path(asset_id, "video"), root / (asset_id + ".mp4"))
                with self.assertRaisesRegex(ValueError, "asset_not_found"):
                    media_pipeline.asset_path("b" * 24, "video")

    def test_render_requires_complete_manual_rights_approval_before_processing(self):
        with self.assertRaisesRegex(ValueError, "rights_evidence_incomplete"):
            media_pipeline.render_vertical_video({}, "c" * 12)

    def test_render_requires_explicit_manual_approval(self):
        payload = {"rights_evidence": {
            "rights_owner": "Studio", "commercial_use": "yes",
            "derivative_use": "yes", "proof_reference": "contract-001",
            "reviewed_by": "Rights manager", "manual_approval": False
        }}
        with self.assertRaisesRegex(ValueError, "manual_rights_approval_required"):
            media_pipeline.render_vertical_video(payload, "c" * 12)


if __name__ == "__main__":
    unittest.main()
