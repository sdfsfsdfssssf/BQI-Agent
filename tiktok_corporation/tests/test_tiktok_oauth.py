import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cryptography.fernet import Fernet
from engine import JobStore
from tiktok_oauth import (
    authorization_url,
    configuration,
    exchange_authorization_code,
    get_valid_access_token,
    persist_tokens,
    public_status,
)


class TikTokOAuthTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode("ascii")
        self.env = {
            "BQI_TIKTOK_CLIENT_KEY": "test-client-key",
            "BQI_TIKTOK_CLIENT_SECRET": "test-client-secret",
            "BQI_TIKTOK_TOKEN_ENCRYPTION_KEY": self.key,
            "BQI_TIKTOK_REDIRECT_URI": "https://bqi-p11-tiktok-corporation.onrender.com/oauth/tiktok/callback",
        }

    def test_configuration_reports_missing_developer_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            result = configuration()
            self.assertFalse(result["configured"])
            self.assertIn("BQI_TIKTOK_CLIENT_KEY", result["missing"])
            self.assertEqual(result["posting_mode"], "draft_upload_only")

    def test_authorization_url_requests_draft_upload_scope_and_state(self):
        with patch.dict(os.environ, self.env, clear=True):
            url = authorization_url("csrf-state-value")
        query = parse_qs(urlparse(url).query)
        self.assertEqual(query["client_key"], ["test-client-key"])
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["scope"], ["user.info.basic,video.upload"])
        self.assertEqual(query["state"], ["csrf-state-value"])
        self.assertEqual(query["redirect_uri"], [self.env["BQI_TIKTOK_REDIRECT_URI"]])

    def test_tokens_are_encrypted_at_rest_and_public_status_hides_them(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, self.env, clear=True):
            store = JobStore(str(Path(tmp) / "oauth.sqlite3"))
            payload = {
                "access_token": "private-access-token",
                "refresh_token": "private-refresh-token",
                "open_id": "test-open-id",
                "scope": "user.info.basic,video.upload",
                "expires_in": 86400,
                "refresh_expires_in": 31536000,
            }
            persist_tokens(store, payload)
            record = store.get_tiktok_oauth_tokens()
            self.assertNotIn("private-access-token", record["access_token_ciphertext"])
            self.assertNotIn("private-refresh-token", record["refresh_token_ciphertext"])
            self.assertEqual(get_valid_access_token(store), "private-access-token")
            status = public_status(store)
            self.assertTrue(status["connected"])
            self.assertEqual(status["open_id"], "test-open-id")
            self.assertNotIn("private-access-token", str(status))
            self.assertNotIn("private-refresh-token", str(status))

    def test_authorization_code_exchange_uses_server_side_form_post(self):
        payload = {
            "access_token": "access",
            "refresh_token": "refresh",
            "open_id": "open-id",
            "scope": "user.info.basic,video.upload",
            "expires_in": 86400,
            "refresh_expires_in": 31536000,
        }
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size): return json.dumps(payload).encode("utf-8")
        with patch.dict(os.environ, self.env, clear=True), patch("tiktok_oauth.urllib.request.urlopen", return_value=FakeResponse()) as request:
            result = exchange_authorization_code("authorization-code")
        self.assertEqual(result["open_id"], "open-id")
        request.assert_called_once()
        sent = request.call_args.args[0]
        self.assertEqual(sent.full_url, "https://open.tiktokapis.com/v2/oauth/token/")
        self.assertIn(b"grant_type=authorization_code", sent.data)
        self.assertIn(b"client_secret=test-client-secret", sent.data)


if __name__ == "__main__":
    unittest.main()
