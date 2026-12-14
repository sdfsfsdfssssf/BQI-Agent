from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SUPPORTED_HOSTS = {"douyin.com", "www.douyin.com", "v.douyin.com"}
MEDIA_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_source_video(
    evidence: dict[str, Any],
    output_dir: str | Path,
    *,
    max_filesize: int = 2_000_000_000,
) -> dict[str, Any]:
    """Download directly from the public Douyin URL using yt-dlp only.

    No alternate media file, third-party source, private API, cookies, proxies,
    or access-control bypasses are used.
    """
    provider = str(evidence.get("platform") or "Douyin").strip().casefold()
    if provider != "douyin":
        raise ValueError("BLOCKED: BQI-Agent chỉ chấp nhận video có nguồn Douyin.")
    folder = Path(output_dir)
    url = _validate_evidence(evidence)
    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError("Thiếu yt-dlp; cài requirements-production.txt.") from exc
    folder.mkdir(parents=True, exist_ok=True)
    for stale in [*folder.glob("source.*"), folder / "source-video-metadata.json"]:
        if stale.is_file():
            stale.unlink()
    options = {
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": str(folder / "source.%(ext)s"),
        "noplaylist": True,
        "max_filesize": max_filesize,
        "retries": 2,
        "fragment_retries": 2,
        "socket_timeout": 30,
        "quiet": True,
        "ignoreerrors": False,
        "restrictfilenames": True,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        if not isinstance(info, dict):
            raise RuntimeError("Nguồn không trả về metadata video hợp lệ.")
        prepared = Path(ydl.prepare_filename(info))
        candidates = [prepared, prepared.with_suffix(".mp4"), *folder.glob("source.*")]
        video = next((p for p in candidates if p.is_file() and p.stat().st_size > 0), None)
        if video is None:
            raise RuntimeError("Tải video không tạo ra tệp media hợp lệ.")
        if video.stat().st_size > max_filesize:
            video.unlink(missing_ok=True)
            raise RuntimeError("Video vượt giới hạn dung lượng cho phép.")
        metadata = {
            "status": "downloaded",
            "source_url": url,
            "platform": "Douyin",
            "source_origin_status": str(evidence.get("source_origin_status") or "identified"),
            "source_owner_status": "unknown" if evidence.get("source_origin_status") == "unknown" else ("identified" if info.get("uploader") else "not_recorded"),
            "title": str(info.get("title") or ""),
            "uploader": str(info.get("uploader") or ""),
            "duration_seconds": info.get("duration"),
            "video_id": str(info.get("id") or ""),
            "local_path": str(video),
            "file_size_bytes": video.stat().st_size,
            "sha256": _sha256_file(video),
            "authorization_basis": str(evidence.get("download_authorization_basis")),
            "download_method": "yt-dlp public Douyin extractor; no cookies/proxy/access-control bypass",
            "savetik_used": False,
        }
    (folder / "source-video-metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return metadata
