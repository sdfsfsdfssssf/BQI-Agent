"""TikTok Content Posting API draft-only video upload helpers."""
from __future__ import annotations

import json
import math
import re
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

INIT_ENDPOINT = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
STATUS_ENDPOINT = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
UPLOAD_HOST = "open-upload.tiktokapis.com"
MAX_VIDEO_BYTES = 256 * 1024 * 1024
CHUNK_BYTES = 10_000_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Upload redirect refused", headers, fp)


def _open_upload(request, timeout):
    # The signed upload URL is untrusted input; do not follow redirects with media bytes.
    opener = urllib.request.build_opener(_NoRedirect)
    return opener.open(request, timeout=timeout)


def chunk_plan(video_size):
    if isinstance(video_size, bool) or not isinstance(video_size, int) or video_size <= 0 or video_size > MAX_VIDEO_BYTES:
        raise ValueError("tiktok_video_size_invalid")
    if video_size <= 64 * 1024 * 1024:
        return video_size, 1
    chunk_size = CHUNK_BYTES
    return chunk_size, math.ceil(video_size / chunk_size)


def _json_request(url, token, payload):
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json; charset=UTF-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read(128 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError("tiktok_api_http_" + str(exc.code)) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError("tiktok_api_unavailable") from exc
    if not isinstance(data, dict):
        raise RuntimeError("tiktok_api_response_invalid")
    error = data.get("error") or {}
    if error.get("code") not in (None, "", "ok"):
        raise RuntimeError("tiktok_api_" + str(error.get("code"))[:80])
    return data.get("data") or {}


def upload_video_as_draft(video_path, access_token, on_initialized=None):
    path = Path(video_path).resolve()
    if path.suffix.lower() != ".mp4" or not path.is_file():
        raise ValueError("tiktok_video_mp4_required")
    video_size = path.stat().st_size
    chunk_size, total_chunks = chunk_plan(video_size)
    with path.open("rb") as handle:
        if handle.read(12)[4:8] != b"ftyp":
            raise ValueError("tiktok_video_mp4_signature_invalid")

    initialized = _json_request(INIT_ENDPOINT, access_token, {
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": video_size,
            "chunk_size": chunk_size,
            "total_chunk_count": total_chunks,
        }
    })
    publish_id = str(initialized.get("publish_id") or "")
    upload_url = str(initialized.get("upload_url") or "")
    if not re.fullmatch(r"[A-Za-z0-9._~:-]{1,64}", publish_id):
        raise RuntimeError("tiktok_upload_init_missing_publish_id")
    if on_initialized:
        on_initialized(publish_id, video_size, total_chunks)

    parsed = urlparse(upload_url)
    if (parsed.scheme != "https" or parsed.hostname != UPLOAD_HOST or parsed.port not in (None, 443)
            or parsed.username or parsed.password or parsed.fragment or not parsed.query):
        return {
            "status": "draft_upload_transfer_failed",
            "publish_id": publish_id,
            "tiktok_status": "PROCESSING_UPLOAD",
            "fail_reason": "upload_url_invalid",
            "video_size_bytes": video_size,
            "chunk_count": total_chunks,
            "posting_mode": "draft_upload_only",
            "publicly_posted": False,
        }

    try:
        with path.open("rb") as handle:
            for index in range(total_chunks):
                start = handle.tell()
                chunk = handle.read() if index == total_chunks - 1 else handle.read(chunk_size)
                if not chunk:
                    raise RuntimeError("tiktok_upload_chunk_empty")
                end = start + len(chunk) - 1
                request = urllib.request.Request(
                    upload_url,
                    data=chunk,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {start}-{end}/{video_size}",
                    },
                    method="PUT",
                )
                with _open_upload(request, timeout=120) as response:
                    expected_status = 201 if index == total_chunks - 1 else 206
                    if response.status != expected_status:
                        raise RuntimeError("tiktok_upload_chunk_status_unexpected")
    except Exception as exc:
        return {
            "status": "draft_upload_transfer_failed",
            "publish_id": publish_id,
            "tiktok_status": "PROCESSING_UPLOAD",
            "fail_reason": type(exc).__name__,
            "video_size_bytes": video_size,
            "chunk_count": total_chunks,
            "posting_mode": "draft_upload_only",
            "publicly_posted": False,
        }

    return {
        "status": "draft_upload_submitted",
        "publish_id": publish_id,
        "tiktok_status": "PROCESSING_UPLOAD",
        "fail_reason": None,
        "video_size_bytes": video_size,
        "chunk_count": total_chunks,
        "posting_mode": "draft_upload_only",
        "publicly_posted": False,
        "next_step": "Mở TikTok > Hộp thư để xem thông báo, chỉnh sửa và tự đăng bản nháp.",
    }


def fetch_upload_status(publish_id, access_token):
    if not re.fullmatch(r"[A-Za-z0-9._~:-]{1,64}", str(publish_id or "")):
        raise ValueError("tiktok_publish_id_invalid")
    data = _json_request(STATUS_ENDPOINT, access_token, {"publish_id": publish_id})
    return {
        "status": str(data.get("status") or "UNKNOWN"),
        "fail_reason": data.get("fail_reason"),
        "uploaded_bytes": data.get("uploaded_bytes"),
    }
