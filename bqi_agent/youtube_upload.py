from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from typing import Any

from .editorial_approval import scripts_sha256


UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def _credentials_from_environment(environ=None):
    env = os.environ if environ is None else environ
    required = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
    missing = [name for name in required if not env.get(name)]
    if missing:
        raise RuntimeError("Thiếu GitHub Actions Secrets: " + ", ".join(missing))
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise RuntimeError("Cài dependencies YouTube API từ requirements.txt trước.") from exc
    credentials = Credentials(
        token=None,
        refresh_token=env["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=env["YOUTUBE_CLIENT_ID"],
        client_secret=env["YOUTUBE_CLIENT_SECRET"],
        scopes=[UPLOAD_SCOPE],
    )
    credentials.refresh(Request())
    return credentials


def upload_video(video_path: str | Path, title: str, description: str, tags: list[str] | None = None,
                 privacy_status: str = "private", credentials=None, environ=None) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    path = Path(video_path)
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Không tìm thấy video MP4 hợp lệ: {path}")
    if not title.strip():
        raise ValueError("Tiêu đề YouTube không được để trống.")
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("privacy_status phải là private, unlisted hoặc public.")
    if privacy_status == "public" and env.get("BQI_ALLOW_PUBLIC_UPLOAD") != "YES":
        raise RuntimeError("Đăng công khai đang khóa.")
    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError("Cài google-api-python-client từ requirements.txt trước.") from exc
    service = build("youtube", "v3", credentials=credentials or _credentials_from_environment(env))
    request = service.videos().insert(
        part="snippet,status",
        body={
            "snippet": {"title": title[:100], "description": description[:5000],
                        "tags": (tags or [])[:500], "categoryId": "23"},
            "status": {"privacyStatus": privacy_status, "selfDeclaredMadeForKids": False},
        },
        media_body=MediaFileUpload(str(path), chunksize=-1, resumable=True, mimetype="video/mp4"),
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    return {
        "video_id": response.get("id"),
        "url": f"https://www.youtube.com/watch?v={response.get('id')}" if response.get("id") else None,
        "privacy_status": privacy_status,
        "upload_status": "uploaded" if response.get("id") else "unknown",
    }


def upload_approved_plan_item(plan_path: str | Path, rank: int, video_format: str,
                              video_path: str | Path, privacy_status: str = "private", environ=None) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    if video_format not in {"long", "short"}:
        raise ValueError("video_format phải là long hoặc short")
    plan_file = Path(plan_path)
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    idea = next((x for x in plan.get("ideas", []) if int(x.get("rank", 0)) == rank), None)
    if not idea:
        raise ValueError(f"Không tìm thấy ý tưởng rank={rank}")
    key = "long_video" if video_format == "long" else "short_video"
    script = idea["scripts"][key]
    approval = script.get("approval") or {}
    expected_script_hash = scripts_sha256(idea.get("scripts") or {})
    if not (
        script.get("status") == "approved"
        and approval.get("approval_method") in {"hash_bound_human_editorial_review", "automated_quality_gate"}
        and approval.get("passed") is True
        and approval.get("script_sha256") == expected_script_hash
        and bool(str(approval.get("reviewer", "")).strip())
        and bool(str(approval.get("approved_at", "")).strip())
        and bool(approval.get("checks"))
        and all((approval.get("checks") or {}).values())
    ):
        raise RuntimeError("Chặn upload: chưa qua cổng duyệt chất lượng hoặc hash kịch bản không khớp.")
    manifest_path = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}-manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("Không tìm thấy production manifest.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("script_sha256") != scripts_sha256(idea.get("scripts") or {}):
        raise RuntimeError("Chặn upload: production manifest không khớp hash kịch bản hiện tại.")
    if not str(manifest.get("voice_provider", "")).startswith("VieNeu-TTS v3 Turbo"):
        raise RuntimeError("Chặn upload: yêu cầu giọng VieNeu-TTS neural tự nhiên.")
    voice_report = manifest.get("voice_render") or {}
    if not (
        voice_report.get("mode") == "speaker_mapped"
        and bool(voice_report.get("speaker_voice_map"))
        and not (voice_report.get("unmapped_speakers_using_default_voice") or [])
    ):
        raise RuntimeError("Chặn upload: chưa có voice preset riêng cho từng nhân vật.")
    source_media = manifest.get("source_video_metadata") or {}
    source_url = str(source_media.get("source_url", "")).strip()
    source_host = (urlsplit(source_url).hostname or "").lower()
    source_path = Path(str(source_media.get("local_path", "")))
    source_evidence = (idea.get("scripts") or {}).get("source_evidence") or {}
    evidence_key = "long_video_source" if video_format == "long" else "short_video_source"
    expected_source = source_evidence.get(evidence_key) if isinstance(source_evidence, dict) else {}
    expected_source = expected_source if isinstance(expected_source, dict) else {}
    expected_source_url = str(expected_source.get("source_url", "")).strip()
    expected_source_id = str(expected_source.get("source_video_id", "")).strip()
    # Production footage is Douyin-only and the downloaded manifest must
    # match the exact URL and video ID approved in the source-evidence package.
    supported_hosts = {"douyin.com", "www.douyin.com", "v.douyin.com"}
    if not (
        source_media.get("status") == "downloaded"
        and urlsplit(source_url).scheme == "https"
        and source_host in supported_hosts
        and expected_source_url
        and source_url.rstrip("/").casefold() == expected_source_url.rstrip("/").casefold()
        and expected_source_id
        and str(source_media.get("video_id", "")).strip() == expected_source_id
        and len(str(source_media.get("authorization_basis", "")).strip()) >= 8
        and source_path.is_file()
        and source_path.stat().st_size > 0
    ):
        raise RuntimeError("Chặn upload: thiếu video nguồn thực tế Douyin khớp URL/ID đã duyệt hoặc căn cứ quyền tải/sử dụng hợp lệ.")
    video = Path(video_path)
    qc_path = video.with_suffix(".qc.json")
    if not qc_path.is_file():
        raise RuntimeError("Chặn upload: chưa có báo cáo technical QC .qc.json.")
    qc = json.loads(qc_path.read_text(encoding="utf-8"))
    if qc.get("passed_preview_technical_qc") is not True:
        raise RuntimeError("Chặn upload: technical QC chưa đạt (bao gồm kiểm tra có âm thanh).")
    qc_checks = qc.get("checks") or {}
    if qc_checks.get("has_audio") is not True or qc_checks.get("has_embedded_subtitles") is not True:
        raise RuntimeError("Chặn upload: video thiếu âm thanh hoặc phụ đề nhúng đã xác minh.")
    if not all(env.get(name) for name in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")):
        raise RuntimeError("Thiếu OAuth YouTube secrets; chưa bắt đầu upload.")
    if manifest.get("publishing_status") in {"uploading", "reconciliation_required"}:
        raise RuntimeError("Upload trước có trạng thái chưa xác định; cần đối chiếu YouTube Studio trước khi thử lại.")
    manifest["publishing_status"] = "uploading"
    manifest["upload_attempt_started_at"] = datetime.now().astimezone().isoformat()
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    description = (
        "Nội dung giải trí từ kênh CHUYỆN SAU 0 GIỜ.\n\n"
        "Video được sản xuất từ nội dung nguồn đã xác minh, bản dịch được cung cấp và vượt qua kiểm tra tự động."
    )
    description += "\n\nNguồn video: " + source_url
    try:
        result = upload_video(video, script["working_title"], description=description,
                              privacy_status=privacy_status, environ=env)
    except Exception:
        manifest["publishing_status"] = "reconciliation_required"
        manifest["upload_error_notice"] = "API call failed after upload intent was persisted; verify YouTube Studio before retry."
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        raise
    if result.get("upload_status") != "uploaded" or not result.get("video_id"):
        manifest["publishing_status"] = "reconciliation_required"
        manifest["upload_error_notice"] = "YouTube API returned no confirmed video ID; verify YouTube Studio before retry."
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError("YouTube API chưa trả về video ID xác nhận; không tự thử lại để tránh đăng trùng.")
    manifest["publishing_status"] = result["upload_status"]
    manifest["youtube_video_id"] = result.get("video_id")
    manifest["youtube_url"] = result.get("url")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
