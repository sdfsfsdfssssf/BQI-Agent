from __future__ import annotations

import hashlib
import json
import re
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

SUPPORTED_HOSTS = {"douyin.com", "www.douyin.com", "v.douyin.com"}
MEDIA_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


COMMONS_LICENSES = {
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
}


def _validate_https_url(url: str, allowed_hosts: set[str]) -> Any:
    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL nguồn không hợp lệ.") from exc
    if (parsed.scheme.lower() != "https" or hostname not in allowed_hosts
            or parsed.username is not None or parsed.password is not None
            or port is not None or parsed.fragment):
        raise ValueError("URL nguồn HTTPS không hợp lệ hoặc nằm ngoài máy chủ được cho phép.")
    return parsed


def _validate_evidence(evidence: dict[str, Any]) -> str:
    url = str(evidence.get("source_url") or "").strip()
    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL nguồn không hợp lệ.") from exc
    if (parsed.scheme.lower() != "https" or hostname not in SUPPORTED_HOSTS
            or parsed.username is not None or parsed.password is not None
            or port is not None or parsed.fragment):
        raise ValueError(
            "Nguồn footage sản xuất chỉ chấp nhận link HTTPS Douyin công khai; "
            "không có thông tin đăng nhập; không chấp nhận cổng tùy chỉnh hoặc fragment."
        )
    if evidence.get("download_authorized") is not True:
        raise ValueError("BLOCKED: nguồn chưa có xác nhận quyền tải/sử dụng.")
    if len(str(evidence.get("download_authorization_basis") or "").strip()) < 8:
        raise ValueError("BLOCKED: thiếu căn cứ xác nhận quyền tải/sử dụng.")
    return url


def _validate_commons_evidence(evidence: dict[str, Any]) -> tuple[str, str, str]:
    page_url = str(evidence.get("source_url") or "").strip()
    page = _validate_https_url(page_url, {"commons.wikimedia.org"})
    if not re.fullmatch(r"/wiki/File:[^?#]+", page.path):
        raise ValueError("Commons source_url phải là trang File: chính thức trên commons.wikimedia.org.")
    media_url = str(evidence.get("media_download_url") or "").strip()
    media = _validate_https_url(media_url, {"upload.wikimedia.org"})
    if not media.path.lower().endswith((".mp4", ".webm", ".mov", ".mkv")):
        raise ValueError("Commons media_download_url phải trỏ trực tiếp tới tệp video được hỗ trợ.")
    license_id = str(evidence.get("license") or "").strip()
    expected_license_url = COMMONS_LICENSES.get(license_id)
    if not expected_license_url or evidence.get("license_url") != expected_license_url:
        raise ValueError("BLOCKED: giấy phép Commons không nằm trong danh sách cho phép hoặc URL giấy phép không khớp.")
    for field in ("creator", "attribution"):
        if len(str(evidence.get(field) or "").strip()) < 3:
            raise ValueError(f"BLOCKED: thiếu trường Commons bắt buộc {field}.")
    if evidence.get("download_authorized") is not True:
        raise ValueError("BLOCKED: nguồn Commons chưa được xác nhận quyền tải.")
    if len(str(evidence.get("download_authorization_basis") or "").strip()) < 8:
        raise ValueError("BLOCKED: thiếu căn cứ giấy phép tải và tái sử dụng.")
    return page_url, media_url, license_id


def _download_commons_media(evidence: dict[str, Any], folder: Path, max_filesize: int) -> dict[str, Any]:
    page_url, media_url, license_id = _validate_commons_evidence(evidence)
    folder.mkdir(parents=True, exist_ok=True)
    for stale in [*folder.glob("source.*"), folder / "source-video-metadata.json"]:
        if stale.is_file():
            stale.unlink()
    extension = Path(urlsplit(media_url).path).suffix.lower()
    target = folder / ("source" + extension)
    digest = hashlib.sha256()
    downloaded = 0
    request = urllib.request.Request(media_url, headers={"User-Agent": "BQI-Agent/1.0 (media ingestion; contact via repository issues)"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            final_url = str(response.geturl())
            final = _validate_https_url(final_url, {"upload.wikimedia.org"})
            if not final.path.lower().endswith((".mp4", ".webm", ".mov", ".mkv")):
                raise ValueError("Commons redirect không còn trỏ tới tệp video trên upload.wikimedia.org.")
            with target.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > max_filesize:
                        raise ValueError("Commons media vượt giới hạn dung lượng.")
                    digest.update(chunk)
                    output.write(chunk)
        if downloaded <= 0:
            raise ValueError("Commons trả về tệp media rỗng.")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    metadata = {
        "status": "downloaded", "source_url": page_url,
        "platform": "Wikimedia Commons", "title": str(evidence.get("working_title_vi") or evidence.get("title") or ""),
        "uploader": str(evidence.get("creator")), "creator": str(evidence.get("creator")),
        "duration_seconds": evidence.get("duration_seconds"), "local_path": str(target),
        "file_size_bytes": downloaded, "sha256": digest.hexdigest(),
        "authorization_basis": str(evidence.get("download_authorization_basis")),
        "download_method": "direct Wikimedia Commons upload host",
        "license": license_id, "license_url": str(evidence.get("license_url")),
        "attribution": str(evidence.get("attribution")),
        "media_download_url": media_url, "savetik_used": False,
    }
    (folder / "source-video-metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return metadata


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
        "source_origin_status": str(evidence.get("source_origin_status") or "identified"),
        "source_owner_status": "unknown" if evidence.get("source_origin_status") == "unknown" else ("identified" if evidence.get("source_owner") else "not_recorded"),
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



def _download_github_release_asset(
    evidence: dict[str, Any], folder: Path, max_filesize: int
) -> dict[str, Any] | None:
    """Fetch an exact, checksum-pinned asset from this public GitHub repository's Release."""
    asset_spec = evidence.get("github_release_asset")
    if asset_spec is None:
        return None
    if not isinstance(asset_spec, dict):
        raise ValueError("github_release_asset phải là JSON object.")
    tag = str(asset_spec.get("tag_name") or "").strip()
    name = str(asset_spec.get("asset_name") or "").strip()
    expected_sha = str(asset_spec.get("sha256") or "").strip().lower()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", tag):
        raise ValueError("GitHub Release tag_name không hợp lệ.")
    if not name or name != Path(name).name or name in {".", ".."}:
        raise ValueError("GitHub Release asset_name phải là tên tệp đơn, không chứa đường dẫn.")
    if Path(name).suffix.lower() not in MEDIA_EXTENSIONS:
        raise ValueError("GitHub Release chỉ nhận asset video mp4, mov, mkv hoặc webm.")
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha):
        raise ValueError("GitHub Release asset bắt buộc có SHA-256 gồm 64 ký tự hex.")

    repository = "sdfsfsdfssssf/BQI-Agent"
    api_url = f"https://api.github.com/repos/{repository}/releases/tags/{quote(tag, safe='')}"
    request = urllib.request.Request(
        api_url,
        headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            release = json.loads(response.read(2 * 1024 * 1024 + 1).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Không truy cập được GitHub Release {tag}: {exc}") from exc
    if len(json.dumps(release)) > 2 * 1024 * 1024:
        raise ValueError("Metadata GitHub Release vượt giới hạn 2 MB.")
    if release.get("tag_name") != tag or release.get("draft") is True:
        raise ValueError("GitHub Release không tồn tại, không khớp tag hoặc vẫn ở trạng thái draft.")
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError("GitHub Release không có danh sách asset hợp lệ.")
    matches = [item for item in assets if isinstance(item, dict) and item.get("name") == name]
    if len(matches) != 1:
        raise ValueError(f"GitHub Release phải có đúng một asset tên {name}.")
    asset = matches[0]
    if asset.get("state") != "uploaded":
        raise ValueError("GitHub Release asset chưa upload hoàn tất.")
    size = asset.get("size")
    if not isinstance(size, int) or size <= 0 or size > max_filesize:
        raise ValueError("GitHub Release asset rỗng hoặc vượt giới hạn dung lượng.")
    download_url = str(asset.get("browser_download_url") or "")
    parsed = urlsplit(download_url)
    expected_prefix = f"/{repository}/releases/download/{quote(tag, safe='')}/"
    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith(expected_prefix)
        or unquote(parsed.path.rsplit("/", 1)[-1]) != name
    ):
        raise ValueError("URL tải asset không khớp GitHub Release của repository BQI-Agent.")

    folder.mkdir(parents=True, exist_ok=True)
    for stale in [*folder.glob("source.*"), folder / "source-video-metadata.json"]:
        if stale.is_file():
            stale.unlink()
    target = folder / ("source" + Path(name).suffix.lower())
    digest = hashlib.sha256()
    downloaded = 0
    try:
        with urllib.request.urlopen(download_url, timeout=60) as response, target.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > max_filesize or downloaded > size:
                    raise ValueError("GitHub Release asset tải về vượt kích thước đã khai báo.")
                digest.update(chunk)
                output.write(chunk)
        if downloaded != size:
            raise ValueError("Kích thước asset tải về không khớp metadata GitHub.")
        actual_sha = digest.hexdigest()
        if actual_sha != expected_sha:
            raise ValueError("SHA-256 asset GitHub Release không khớp source evidence.")
    except Exception:
        target.unlink(missing_ok=True)
        raise

    source_url = str(evidence["source_url"])
    parsed_source = urlsplit(source_url)
    match = re.search(r"/video/(\d+)", parsed_source.path)
    video_id = str(evidence.get("source_video_id") or (match.group(1) if match else "")).strip()
    metadata = {
        "status": "downloaded",
        "source_url": source_url,
        "platform": "Douyin",
        "source_origin_status": str(evidence.get("source_origin_status") or "identified"),
        "source_owner_status": "unknown" if evidence.get("source_origin_status") == "unknown" else ("identified" if evidence.get("source_owner") else "not_recorded"),
        "title": str(evidence.get("working_title_vi") or ""),
        "uploader": str(evidence.get("source_owner") or ""),
        "duration_seconds": None,
        "video_id": video_id,
        "local_path": str(target),
        "file_size_bytes": downloaded,
        "sha256": actual_sha,
        "authorization_basis": str(evidence.get("download_authorization_basis")),
        "download_method": "github_release_asset",
        "github_release": {"tag_name": tag, "asset_name": name, "asset_id": asset.get("id")},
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
    provider = str(evidence.get("platform") or "Douyin").strip().casefold()
    folder = Path(output_dir)
    if provider in {"wikimedia commons", "wikimedia_commons", "commons"}:
        return _download_commons_media(evidence, folder, max_filesize)
    if provider != "douyin":
        raise ValueError("BLOCKED: nền tảng nguồn không được hỗ trợ.")
    url = _validate_evidence(evidence)
    supplied = _copy_owner_supplied_media(evidence, folder, max_filesize)
    if supplied is not None:
        return supplied
    release_asset = _download_github_release_asset(evidence, folder, max_filesize)
    if release_asset is not None:
        return release_asset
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
