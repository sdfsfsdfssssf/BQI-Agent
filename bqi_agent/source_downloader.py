from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

# Public platforms with yt-dlp extractors or direct media support. This is a
# discovery/download allowlist, not a statement that any item is reusable.
SUPPORTED_HOSTS = {
    "bilibili.com", "www.bilibili.com", "m.bilibili.com",
    "youtube.com", "www.youtube.com", "youtu.be",
    "douyin.com", "www.douyin.com", "v.douyin.com",
    "kuaishou.com", "www.kuaishou.com", "v.kuaishou.com",
    "vimeo.com", "www.vimeo.com", "player.vimeo.com",
    "dailymotion.com", "www.dailymotion.com", "dai.ly",
    "archive.org", "www.archive.org",
    "commons.wikimedia.org",
}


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
            "URL nguồn phải là HTTPS từ host công khai được hỗ trợ, không có thông tin đăng nhập, "
            "cổng tùy chỉnh hoặc fragment."
        )
    if evidence.get("download_authorized") is not True:
        raise ValueError("BLOCKED: nguồn chưa có xác nhận quyền tải/sử dụng.")
    if len(str(evidence.get("download_authorization_basis") or "").strip()) < 8:
        raise ValueError("BLOCKED: thiếu căn cứ xác nhận quyền tải/sử dụng.")
    return url


def download_source_video(evidence: dict[str, Any], output_dir: str | Path, *, max_filesize: int = 2_000_000_000) -> dict[str, Any]:
    """Download a public source only with documented reuse authorization; never bypass access controls."""
    url = _validate_evidence(evidence)
    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError("Thiếu yt-dlp; cài requirements-production.txt.") from exc
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    # This folder is dedicated to one source asset. Remove only prior outputs
    # from this downloader so a failed run can never reuse yesterday's video.
    for stale in [*folder.glob("source.*"), folder / "source-video-metadata.json"]:
        if stale.is_file():
            stale.unlink()
    options = {"format":"bv*+ba/b","merge_output_format":"mp4","outtmpl":str(folder/"source.%(ext)s"),"noplaylist":True,"max_filesize":max_filesize,"retries":2,"fragment_retries":2,"socket_timeout":30,"quiet":True,"ignoreerrors":False,"restrictfilenames":True}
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
        metadata = {"status":"downloaded","source_url":url,"platform":str(evidence.get("platform") or info.get("extractor_key") or ""),"title":str(info.get("title") or ""),"uploader":str(info.get("uploader") or ""),"duration_seconds":info.get("duration"),"video_id":str(info.get("id") or ""),"local_path":str(video),"file_size_bytes":video.stat().st_size,"authorization_basis":str(evidence.get("download_authorization_basis")),"download_method":"yt-dlp public extractor; no cookies/proxy/access-control bypass"}
    (folder/"source-video-metadata.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding="utf-8")
    return metadata
