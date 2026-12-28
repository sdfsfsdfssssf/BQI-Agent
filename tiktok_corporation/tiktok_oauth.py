"""TikTok Login Kit OAuth helpers. Draft-upload scope only; no automatic publishing."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request


AUTHORIZATION_ENDPOINT = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_ENDPOINT = "https://open.tiktokapis.com/v2/oauth/token/"
DEFAULT_REDIRECT_URI = "https://bqi-p11-tiktok-corporation.onrender.com/oauth/tiktok/callback"
REQUESTED_SCOPES = ("user.info.basic", "video.upload")


def configuration():
    client_key = os.environ.get("BQI_TIKTOK_CLIENT_KEY", "").strip()
    client_secret = os.environ.get("BQI_TIKTOK_CLIENT_SECRET", "").strip()
    encryption_key = os.environ.get("BQI_TIKTOK_TOKEN_ENCRYPTION_KEY", "").strip()
    redirect_uri = os.environ.get("BQI_TIKTOK_REDIRECT_URI", DEFAULT_REDIRECT_URI).strip()
    missing = []
    if not client_key:
        missing.append("BQI_TIKTOK_CLIENT_KEY")
    if not client_secret:
        missing.append("BQI_TIKTOK_CLIENT_SECRET")
    if not encryption_key:
        missing.append("BQI_TIKTOK_TOKEN_ENCRYPTION_KEY")
    if not redirect_uri.startswith("https://"):
        missing.append("BQI_TIKTOK_REDIRECT_URI_HTTPS")
    return {
        "configured": not missing,
        "missing": missing,
        "client_key": client_key,
        "client_secret": client_secret,
        "encryption_key": encryption_key,
        "redirect_uri": redirect_uri,
        "scopes": list(REQUESTED_SCOPES),
        "posting_mode": "draft_upload_only",
        "direct_post_enabled": False,
    }


def authorization_url(state):
    config = configuration()
    if not config["configured"]:
        raise RuntimeError("tiktok_oauth_not_configured")
    params = {
        "client_key": config["client_key"],
        "response_type": "code",
        "scope": ",".join(REQUESTED_SCOPES),
        "redirect_uri": config["redirect_uri"],
        "state": state,
    }
    return AUTHORIZATION_ENDPOINT + "?" + urllib.parse.urlencode(params)


def _token_request(form):
    body = urllib.parse.urlencode(form).encode("utf-8")
    request = urllib.request.Request(
        TOKEN_ENDPOINT,
        data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Cache-Control": "no-cache",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read(64 * 1024).decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError("tiktok_token_exchange_failed") from exc
    if not isinstance(payload, dict) or payload.get("error") not in (None, "", "ok"):
        raise RuntimeError("tiktok_token_exchange_rejected")
    if not payload.get("access_token") or not payload.get("refresh_token") or not payload.get("open_id"):
        raise RuntimeError("tiktok_token_response_incomplete")
    return payload


def exchange_authorization_code(code):
    config = configuration()
    if not config["configured"]:
        raise RuntimeError("tiktok_oauth_not_configured")
    if not isinstance(code, str) or not code or len(code) > 4096:
        raise ValueError("tiktok_authorization_code_invalid")
    return _token_request({
        "client_key": config["client_key"],
        "client_secret": config["client_secret"],
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": config["redirect_uri"],
    })


def _fernet():
    config = configuration()
    if not config["encryption_key"]:
        raise RuntimeError("tiktok_token_encryption_not_configured")
    try:
        from cryptography.fernet import Fernet
        return Fernet(config["encryption_key"].encode("ascii"))
    except Exception as exc:
        raise RuntimeError("tiktok_token_encryption_key_invalid") from exc


def persist_tokens(store, payload):
    fernet = _fernet()
    now = time.time()
    store.save_tiktok_oauth_tokens(
        fernet.encrypt(payload["access_token"].encode("utf-8")).decode("ascii"),
        fernet.encrypt(payload["refresh_token"].encode("utf-8")).decode("ascii"),
        str(payload["open_id"]),
        str(payload.get("scope", "")),
        now + max(0, int(payload.get("expires_in", 0))),
        now + max(0, int(payload.get("refresh_expires_in", 0))),
    )


def get_valid_access_token(store):
    record = store.get_tiktok_oauth_tokens()
    if not record:
        raise RuntimeError("tiktok_account_not_connected")
    fernet = _fernet()
    if float(record["access_expires_at"]) > time.time() + 300:
        return fernet.decrypt(record["access_token_ciphertext"].encode("ascii")).decode("utf-8")
    if float(record["refresh_expires_at"]) <= time.time():
        raise RuntimeError("tiktok_refresh_token_expired")
    refresh_token = fernet.decrypt(record["refresh_token_ciphertext"].encode("ascii")).decode("utf-8")
    config = configuration()
    payload = _token_request({
        "client_key": config["client_key"],
        "client_secret": config["client_secret"],
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    })
    persist_tokens(store, payload)
    refreshed = store.get_tiktok_oauth_tokens()
    return fernet.decrypt(refreshed["access_token_ciphertext"].encode("ascii")).decode("utf-8")


def public_status(store):
    config = configuration()
    record = store.get_tiktok_oauth_tokens()
    return {
        "configured": config["configured"],
        "missing": config["missing"],
        "redirect_uri": config["redirect_uri"],
        "requested_scopes": config["scopes"],
        "connected": bool(record),
        "open_id": record["open_id"] if record else None,
        "granted_scopes": str(record["scope"]).split(",") if record else [],
        "access_token_expires_at": record["access_expires_at"] if record else None,
        "refresh_token_expires_at": record["refresh_expires_at"] if record else None,
        "posting_mode": "draft_upload_only",
        "direct_post_enabled": False,
        "note": "Chỉ tải bản nháp lên TikTok; chưa bật đăng công khai tự động.",
    }
