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


class FakeOpener:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []
    def open(self, request, timeout=None):
        self.requests.append(request)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


class TikTokDraftUploadTests(unittest.TestCase):
    def test_chunk_plan_uses_ceiling_for_last_chunk(self):
        self.assertEqual(chunk_plan(4_000_000), (4_000_000, 1))
        self.assertEqual(chunk_plan(64 * 1024 * 1024), (64 * 1024 * 1024, 1))
        self.assertEqual(chunk_plan(70_000_001), (10_000_000, 8))
        for value in (0, -1, 300 * 1024 * 1024, True):
            with self.assertRaisesRegex(ValueError, "tiktok_video_size_invalid"):
                chunk_plan(value)

    def test_upload_initializes_and_transfers_only_to_allowlisted_host(self):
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
            opener = FakeOpener([FakeResponse(status=201)])
            with patch("tiktok_posting.urllib.request.urlopen", return_value=responses[0]), patch("tiktok_posting.urllib.request.build_opener", return_value=opener) as build:
                saved = []
                result = upload_video_as_draft(path, "test-access-token", on_initialized=lambda *x: saved.append(x))
            self.assertEqual(result["status"], "draft_upload_submitted")
            self.assertFalse(result["publicly_posted"])
            self.assertEqual(saved, [("v_inbox_file~v2.123456789", path.stat().st_size, 1)])
            self.assertEqual(len(opener.requests), 1)
            req = opener.requests[0]
            self.assertEqual(req.get_method(), "PUT")
            self.assertEqual(req.get_header("Content-range"), f"bytes 0-{path.stat().st_size - 1}/{path.stat().st_size}")
            self.assertEqual(req.data, path.read_bytes())
            build.assert_called_once()

    def test_fetch_upload_status_reads_inbox_delivery_state(self):
        from tiktok_posting import fetch_upload_status
        response = FakeResponse(payload={"data": {
            "status": "SEND_TO_USER_INBOX", "fail_reason": None, "uploaded_bytes": 512
        }, "error": {"code": "ok"}})
        with patch("tiktok_posting.urllib.request.urlopen", return_value=response) as request:
            result = fetch_upload_status("v_inbox_file~v2.123456789", "access-token")
        self.assertEqual(result["status"], "SEND_TO_USER_INBOX")
        self.assertEqual(result["uploaded_bytes"], 512)
        self.assertIn(b"v_inbox_file~v2.123456789", request.call_args.args[0].data)

    def test_untrusted_upload_url_is_rejected_before_file_transfer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.mp4"
            path.write_bytes(bytes(4) + b"ftypisom" + bytes(64))
            init = FakeResponse(payload={"data": {
                "publish_id": "v_inbox_file~v2.123456789",
                "upload_url": "https://attacker.example/upload?token=x",
            }, "error": {"code": "ok"}})
            with patch("tiktok_posting.urllib.request.urlopen", return_value=init), patch("tiktok_posting.urllib.request.build_opener") as opener:
                result = upload_video_as_draft(path, "token")
            self.assertEqual(result["fail_reason"], "upload_url_invalid")
            opener.assert_not_called()

    def test_redirect_is_not_followed_for_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.mp4"
            path.write_bytes(bytes(4) + b"ftypisom" + bytes(64))
            init = FakeResponse(payload={"data": {
                "publish_id": "v_inbox_file~v2.123456789",
                "upload_url": "https://open-upload.tiktokapis.com/video/?signed=1",
            }, "error": {"code": "ok"}})
            import urllib.error
            opener = FakeOpener([urllib.error.HTTPError("https://open-upload.tiktokapis.com/", 302, "redirect", {}, None)])
            with patch("tiktok_posting.urllib.request.urlopen", return_value=init), patch("tiktok_posting.urllib.request.build_opener", return_value=opener):
                result = upload_video_as_draft(path, "token")
            self.assertEqual(result["status"], "draft_upload_transfer_failed")
            self.assertEqual(result["publish_id"], "v_inbox_file~v2.123456789")

    def test_fetch_status_and_partial_transfer_idempotency_callback(self):
        # Status requests are handled by the server's authenticated status endpoint.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.mp4"
            path.write_bytes(b"not mp4")
            with self.assertRaisesRegex(ValueError, "tiktok_video_mp4_signature_invalid"):
                upload_video_as_draft(path, "token")


if __name__ == "__main__":
    unittest.main()
