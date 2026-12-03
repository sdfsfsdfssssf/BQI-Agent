from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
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
    if not (
        script.get("status") == "approved"
        and approval.get("approval_method") == "automated_quality_gate"
        and approval.get("passed") is True
        and bool(approval.get("checks"))
        and all((approval.get("checks") or {}).values())
    ):
        raise RuntimeError("Chặn upload: kịch bản chưa vượt qua automated_quality_gate.")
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
    visuals_folder = plan_file.parent / "production" / f"idea-{rank:02d}-{video_format}"
    visuals_path = visuals_folder / "stock-footage-manifest.json"
    if not visuals_path.is_file():
        visuals_path = visuals_folder / "visuals-manifest.json"
    if not visuals_path.is_file():
        raise RuntimeError("Chặn upload: thiếu manifest footage thật.")
    visuals = json.loads(visuals_path.read_text(encoding="utf-8"))
    scenes = script.get("sections") if video_format == "long" else script.get("beats")
    stock_assets = visuals.get("assets") or []
    stock_files = visuals.get("files") or []
    if not (
        visuals.get("asset_origin") == "licensed_stock_video_api"
        and len(stock_assets) == len(scenes or [])
        and len(stock_files) == len(scenes or [])
        and all(Path(p).is_file() and Path(p).suffix.lower() == ".mp4" for p in stock_files)
        and all(
            (
                asset.get("provider") == "Pixabay"
                and asset.get("license") == "Pixabay Content License"
                and str(asset.get("source_url", "")).startswith("https://pixabay.com/videos/")
            ) or (
                asset.get("provider") == "Pexels"
                and asset.get("license") == "Pexels License"
                and str(asset.get("source_url", "")).startswith("https://www.pexels.com/video/")
            )
            for asset in stock_assets
        )
    ):
        raise RuntimeError("Chặn upload: video phải có footage thật đủ cho mọi cảnh.")
    video = Path(video_path)
    qc_path = video.with_suffix(".qc.json")
    if not qc_path.is_file():
        raise RuntimeError("Chặn upload: chưa có báo cáo technical QC .qc.json.")
    qc = json.loads(qc_path.read_text(encoding="utf-8"))
    if qc.get("passed_preview_technical_qc") is not True:
        raise RuntimeError("Chặn upload: technical QC chưa đạt (bao gồm kiểm tra có âm thanh).")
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
    attributions = manifest.get("attributions") or []
    if attributions:
        description += "\n\nGhi công và giấy phép do nhà cung cấp công bố:\n" + "\n".join(attributions)
    stock_credits = [
        f"- Footage: {asset.get('creator') or 'Pixabay contributor'} / Pixabay: {asset.get('source_url')}"
        for asset in stock_assets
    ]
    description += "\n\nNguồn footage:\n" + "\n".join(stock_credits)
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
