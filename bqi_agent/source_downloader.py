from __future__ import annotations

import hashlib
import json
import re
import shutil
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


def _validate_evidence(evidence: dict[str, Any]) -> str:
    url = str(evidence.get("source_url") or "").strip()
    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL nguồn không hợp lệ.") from exc
    if (
        parsed.scheme.lower() != "https"
        or hostname not in SUPPORTED_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port is not None
        or parsed.fragment
    ):
        raise ValueError(
            "Nguồn footage sản xuất chỉ chấp nhận link HTTPS Douyin công khai; "
            "không có thông tin đăng nhập; không chấp nhận cổng tùy chỉnh hoặc fragment."
        )
    if evidence.get("download_authorized") is not True:
        raise ValueError("BLOCKED: nguồn chưa có xác nhận quyền tải/sử dụng.")
    if len(str(evidence.get("download_authorization_basis") or "").strip()) < 8:
        raise ValueError("BLOCKED: thiếu căn cứ xác nhận quyền tải/sử dụng.")
    return url


def _copy_owner_supplied_media(evidence: dict[str, Any], folder: Path, max_filesize: int) -> dict[str, Any] | None:
    """Use a media file supplied by the rights holder/editor; never fetch a third-party page."""
    raw_path = str(evidence.get("provided_media_path") or "").strip()
    if not raw_path:
        return None
    supplied = Path(raw_path)
    if supplied.is_absolute() or ".." in supplied.parts:
        raise ValueError("provided_media_path phải là đường dẫn tương đối bên trong workspace.")
    workspace = Path.cwd().resolve()
    source = (workspace / supplied).resolve()
    if not source.is_relative_to(workspace):
        raise ValueError("provided_media_path nằm ngoài workspace.")
    if not source.is_file() or source.suffix.lower() not in MEDIA_EXTENSIONS:
        raise ValueError("Tệp video do chủ sở hữu cung cấp không tồn tại hoặc có định dạng không hỗ trợ.")
    size = source.stat().st_size
    if size <= 0 or size > max_filesize:
        raise ValueError("Tệp video nguồn rỗng hoặc vượt giới hạn dung lượng.")
    folder.mkdir(parents=True, exist_ok=True)
    for stale in [*folder.glob("source.*"), folder / "source-video-metadata.json"]:
        if stale.is_file():
            stale.unlink()
    target = folder / ("source" + source.suffix.lower())
    shutil.copy2(source, target)
    digest = _sha256_file(target)
    parsed = urlsplit(str(evidence["source_url"]))
    match = re.search(r"/video/(\d+)", parsed.path)
    video_id = str(evidence.get("source_video_id") or (match.group(1) if match else "")).strip()
    metadata = {
        "status": "downloaded",
        "source_url": str(evidence["source_url"]),
        "platform": "Douyin",
        "title": str(evidence.get("working_title_vi") or ""),
        "uploader": str(evidence.get("source_owner") or ""),
        "duration_seconds": None,
        "video_id": video_id,
        "local_path": str(target),
        "file_size_bytes": size,
        "sha256": digest,
        "authorization_basis": str(evidence.get("download_authorization_basis")),
        "download_method": "owner_supplied_media_file",
        "savetik_used": False,
    }
    (folder / "source-video-metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return metadata


def download_source_video(
    evidence: dict[str, Any],
    output_dir: str | Path,
    *,
    max_filesize: int = 2_000_000_000,
) -> dict[str, Any]:
    """Use an owner-supplied file first, then the public yt-dlp Douyin extractor.

    No downloader website scraping, private API, cookies, proxies, or access-control
    bypasses are used. SaveTik remains a manual browser option only.
    """
    url = _validate_evidence(evidence)
    folder = Path(output_dir)
    supplied = _copy_owner_supplied_media(evidence, folder, max_filesize)
    if supplied is not None:
        return supplied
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
