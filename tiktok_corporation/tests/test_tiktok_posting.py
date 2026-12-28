import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tiktok_posting import chunk_plan, upload_video_as_draft


class FakeResponse:
    def __init__(self, status=200, payload=None):
        self.status = status
        self.payload = payload or {}
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, size):
        return json.dumps(self.payload).encode("utf-8")


class TikTokDraftUploadTests(unittest.TestCase):
    def test_chunk_plan_obeys_tiktok_size_rules(self):
        self.assertEqual(chunk_plan(4_000_000), (4_000_000, 1))
        self.assertEqual(chunk_plan(64 * 1024 * 1024), (64 * 1024 * 1024, 1))
        self.assertEqual(chunk_plan(70_000_000), (10_000_000, 7))
        with self.assertRaisesRegex(ValueError, "tiktok_video_size_invalid"):
            chunk_plan(0)
        with self.assertRaisesRegex(ValueError, "tiktok_video_size_invalid"):
            chunk_plan(300 * 1024 * 1024)

    def test_upload_video_as_draft_initializes_and_transfers_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.mp4"
            path.write_bytes(bytes(4) + b"ftypisom" + bytes(256))
            responses = [
                FakeResponse(payload={"data": {
                    "publish_id": "v_inbox_file~v2.123456789",
                    "upload_url": "https://open-upload.tiktokapis.com/video/?upload_id=123&upload_token=abc",
                }, "error": {"code": "ok"}}),
                FakeResponse(status=201),
            ]
            with patch("tiktok_posting.urllib.request.urlopen", side_effect=responses) as request:
                result = upload_video_as_draft(path, "test-access-token")
            self.assertEqual(result["status"], "draft_upload_submitted")
            self.assertEqual(result["tiktok_status"], "PROCESSING_UPLOAD")
            self.assertFalse(result["publicly_posted"])
            self.assertEqual(request.call_count, 2)
            init_request = request.call_args_list[0].args[0]
            init_payload = json.loads(init_request.data)
            self.assertEqual(init_payload["source_info"]["source"], "FILE_UPLOAD")
            put_request = request.call_args_list[1].args[0]
            self.assertEqual(put_request.get_method(), "PUT")
            self.assertEqual(put_request.get_header("Content-range"), f"bytes 0-{path.stat().st_size - 1}/{path.stat().st_size}")
            self.assertEqual(put_request.data, path.read_bytes())

    def test_fetch_upload_status_reads_tiktok_inbox_state(self):
        from tiktok_posting import fetch_upload_status
        response = FakeResponse(payload={"data": {"status": "SEND_TO_USER_INBOX", "fail_reason": None, "uploaded_bytes": 512}, "error": {"code": "ok"}})
        with patch("tiktok_posting.urllib.request.urlopen", return_value=response) as request:
            result = fetch_upload_status("v_inbox_file~v2.123456789", "access-token")
        self.assertEqual(result["status"], "SEND_TO_USER_INBOX")
        self.assertEqual(result["uploaded_bytes"], 512)
        sent = request.call_args.args[0]
        self.assertIn(b"v_inbox_file~v2.123456789", sent.data)

    def test_upload_rejects_untrusted_upload_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.mp4"
            path.write_bytes(bytes(4) + b"ftypisom" + bytes(64))
            fake = FakeResponse(payload={"data": {
                "publish_id": "v_inbox_file~v2.123456789",
                "upload_url": "https://attacker.example/upload?token=x",
            }, "error": {"code": "ok"}})
            with patch("tiktok_posting.urllib.request.urlopen", return_value=fake):
                result = upload_video_as_draft(path, "token")
            self.assertEqual(result["status"], "draft_upload_transfer_failed")
            self.assertEqual(result["publish_id"], "v_inbox_file~v2.123456789")
            self.assertEqual(result["fail_reason"], "upload_url_invalid")

    def test_partial_upload_failure_preserves_publish_id_for_status_check(self):
        import urllib.error
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.mp4"
            path.write_bytes(bytes(4) + b"ftypisom" + bytes(256))
            initialized = FakeResponse(payload={"data": {
                "publish_id": "v_inbox_file~v2.123456789",
                "upload_url": "https://open-upload.tiktokapis.com/video/?upload_id=123&upload_token=abc",
            }, "error": {"code": "ok"}})
            with patch("tiktok_posting.urllib.request.urlopen", side_effect=[initialized, urllib.error.URLError("offline")]):
                result = upload_video_as_draft(path, "token")
            self.assertEqual(result["status"], "draft_upload_transfer_failed")
            self.assertEqual(result["publish_id"], "v_inbox_file~v2.123456789")
            self.assertEqual(result["tiktok_status"], "PROCESSING_UPLOAD")

    def test_upload_rejects_non_mp4_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.mp4"
            path.write_bytes(b"not an mp4")
            with self.assertRaisesRegex(ValueError, "tiktok_video_mp4_signature_invalid"):
                upload_video_as_draft(path, "token")


if __name__ == "__main__":
    unittest.main()
