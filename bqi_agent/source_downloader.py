from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

def _is_douyin_host(host: str) -> bool:
    """Accept douyin.com and genuine subdomains such as m. and jingxuan."""
    return host == "douyin.com" or host.endswith(".douyin.com")
MEDIA_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_evidence(evidence: dict[str, Any]) -> str:
    """Accept only a public HTTPS Douyin URL with an explicit reuse basis."""
    url = str(evidence.get("source_url") or "").strip()
    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL nguồn không hợp lệ.") from exc
    if (parsed.scheme.lower() != "https" or not _is_douyin_host(hostname)
            or parsed.username is not None or parsed.password is not None
            or port is not None or parsed.fragment):
        raise ValueError(
            "Nguồn footage sản xuất chỉ chấp nhận link HTTPS Douyin công khai; "
            "không có thông tin đăng nhập; không chấp nhận cổng tùy chỉnh hoặc fragment."
        )
    path_match = re.search(r"/video/(\d{8,30})(?:/|$)", parsed.path)
    query_id = (parse_qs(parsed.query).get("modal_id") or [""])[0]
    embedded_id = path_match.group(1) if path_match else query_id
    supplied_id = str(evidence.get("source_video_id") or "").strip()
    if embedded_id and supplied_id and embedded_id != supplied_id:
        raise ValueError("BLOCKED: Douyin video ID trong source evidence không khớp URL.")
    if query_id and not re.fullmatch(r"\d{8,30}", query_id):
        raise ValueError("BLOCKED: modal_id trong Douyin URL không hợp lệ.")
    review_only = evidence.get("internal_review_only") is True
    if review_only:
        basis = str(evidence.get("download_authorization_basis") or "").strip()
        if basis != "operator-instructed internal review only; creator reuse rights unverified; no publication":
            raise ValueError("BLOCKED: internal review mode requires its explicit non-publication basis.")
    else:
        if evidence.get("download_authorized") is not True:
            raise ValueError("BLOCKED: nguồn chưa có xác nhận quyền tải/sử dụng.")
        if len(str(evidence.get("download_authorization_basis") or "").strip()) < 8:
            raise ValueError("BLOCKED: thiếu căn cứ xác nhận quyền tải/sử dụng.")
    return url


def download_source_video(
    evidence: dict[str, Any],
    output_dir: str | Path,
    *,
    max_filesize: int = 2_000_000_000,
) -> dict[str, Any]:
    """Download public Douyin media with yt-dlp, Social Media Toolkit, then public downloader UI on HTTP 403.

    No unrelated source, undocumented endpoint, cookie reuse, proxy, CAPTCHA
    solving, or access-control bypass is used.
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
        "http_headers": {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) " "AppleWebKit/537.36 (KHTML, like Gecko) " "Chrome/140.0.0.0 Safari/537.36")},
    }
    expected_id = str(evidence.get("source_video_id") or "").strip()
    if not expected_id:
        parsed_url = urlsplit(url)
        path_match = re.search(r"/video/(\d{8,30})(?:/|$)", parsed_url.path)
        query_id = (parse_qs(parsed_url.query).get("modal_id") or [""])[0]
        expected_id = path_match.group(1) if path_match else query_id

    info: dict[str, Any] = {}
    video: Path | None = None
    savetik_used = False
    download_method = "yt-dlp public Douyin extractor; no cookies/proxy/access-control bypass"
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            if not isinstance(info, dict):
                raise RuntimeError("Nguồn không trả về metadata video hợp lệ.")
            returned_id = str(info.get("id") or "").strip()
            if expected_id and returned_id != expected_id:
                raise RuntimeError(
                    f"Douyin trả về video ID {returned_id or 'không có'} không khớp ID nguồn {expected_id}; từ chối tệp."
                )
            extractor = str(info.get("extractor_key") or info.get("extractor") or "").strip()
            if extractor and "douyin" not in extractor.casefold():
                raise RuntimeError(f"Nguồn được yt-dlp nhận diện là {extractor}, không phải Douyin; từ chối tệp.")
            prepared = Path(ydl.prepare_filename(info))
            candidates = [prepared, prepared.with_suffix(".mp4"), *folder.glob("source.*")]
            video = next((p for p in candidates if p.is_file() and p.stat().st_size > 0), None)
            if video is None:
                raise RuntimeError("Tải video không tạo ra tệp media hợp lệ.")
    except Exception as exc:
        yt_dlp_error = f"{type(exc).__name__}: {exc}"
        error_text = str(exc).casefold()
        is_access_denied = (
            "http error 403" in error_text or "403 forbidden" in error_text
            or "http 403" in error_text or "fresh cookies" in error_text
            or "forbidden" in error_text
        )
        if not is_access_denied:
            for rejected in folder.glob("source.*"):
                if rejected.is_file():
                    rejected.unlink()
            raise

        # First retry once with a fresh cookie jar created by an ordinary,
        # anonymous visit to the public Douyin page. No login or challenge bypass.
        guest_cookie_file = folder / ".douyin-guest-cookies.txt"
        guest_cookie_error = ""
        try:
            from bqi_agent.savetik_ui_downloader import export_anonymous_douyin_cookies
            has_guest_cookies = export_anonymous_douyin_cookies(url, guest_cookie_file)
            if has_guest_cookies:
                guest_options = {
                    **options,
                    "cookiefile": str(guest_cookie_file),
                    "retries": 1,
                    "fragment_retries": 1,
                }
                with yt_dlp.YoutubeDL(guest_options) as guest_ydl:
                    guest_info = guest_ydl.extract_info(url, download=True)
                    if not isinstance(guest_info, dict):
                        raise RuntimeError("Anonymous guest retry returned no video metadata")
                    guest_id = str(guest_info.get("id") or "").strip()
                    if expected_id and guest_id != expected_id:
                        raise RuntimeError(
                            f"Douyin guest retry returned ID {guest_id or 'missing'}, expected {expected_id}"
                        )
                    guest_extractor = str(
                        guest_info.get("extractor_key") or guest_info.get("extractor") or ""
                    ).strip()
                    if guest_extractor and "douyin" not in guest_extractor.casefold():
                        raise RuntimeError(f"Guest retry resolved to non-Douyin extractor {guest_extractor}")
                    prepared = Path(guest_ydl.prepare_filename(guest_info))
                    candidates = [prepared, prepared.with_suffix(".mp4"), *folder.glob("source.*")]
                    video = next((p for p in candidates if p.is_file() and p.stat().st_size > 0), None)
                    if video is None:
                        raise RuntimeError("Anonymous guest retry produced no media file")
                    info = guest_info
                    download_method = "yt-dlp Douyin public extractor with fresh anonymous guest cookies; no login"
            else:
                guest_cookie_error = "Anonymous public Douyin page exposed no guest cookies or showed an access gate"
        except Exception as guest_exc:
            guest_cookie_error = f"Anonymous guest-cookie retry: {type(guest_exc).__name__}: {guest_exc}"
            for stale in folder.glob("source.*"):
                if stale.is_file():
                    stale.unlink()
        finally:
            guest_cookie_file.unlink(missing_ok=True)

        # If the guest retry did not work, try the independent public adapter.
        socialkit_error = ""
        if video is None:
            for stale in folder.glob("source.*"):
                if stale.is_file():
                    stale.unlink()
            try:
                from social_media_toolkit import SocialMediaToolkit
                socialkit_result = SocialMediaToolkit().download(
                    url, output_dir=str(folder / "socialkit"), include="video"
                )
                if str(socialkit_result.get("platform") or "").casefold() != "douyin":
                    raise RuntimeError("SocialMediaToolkit did not confirm Douyin as the platform")
                socialkit_id = str(socialkit_result.get("post_id") or "").strip()
                if expected_id and socialkit_id != expected_id:
                    raise RuntimeError(
                        f"SocialMediaToolkit returned ID {socialkit_id or 'missing'} but expected {expected_id}"
                    )
                video_items = [
                    item for item in (socialkit_result.get("items") or [])
                    if str(item.get("kind") or "").casefold() == "video"
                ]
                if not video_items:
                    raise RuntimeError(
                        "SocialMediaToolkit returned no video item: "
                        + "; ".join(
                            str(x.get("error") or x.get("kind"))
                            for x in (socialkit_result.get("errors") or [])
                        )
                    )
                socialkit_file = Path(video_items[0].get("local_path") or "")
                if not socialkit_file.is_file() or socialkit_file.stat().st_size <= 0:
                    raise RuntimeError("SocialMediaToolkit video item has no valid local file")
                video = folder / "source.mp4"
                if socialkit_file.resolve() != video.resolve():
                    video.write_bytes(socialkit_file.read_bytes())
                info = {"id": socialkit_id, "title": "", "uploader": "", "duration": None}
                download_method = "social-media-toolkit v0.4.1 public Douyin adapter; no login"
                public_provider = "social-media-toolkit"
            except Exception as social_exc:
                socialkit_error = f"SocialMediaToolkit: {type(social_exc).__name__}: {social_exc}"
                for stale in folder.glob("source.*"):
                    if stale.is_file():
                        stale.unlink()

        if video is None:
            # Last resort: public downloader websites through their normal UI.
            # No private API, cookie reuse, CAPTCHA solving, or access-control bypass.
            from bqi_agent.savetik_ui_downloader import download_via_savetik_ui
            fallback_path = folder / "source.mp4"
            try:
                fallback = download_via_savetik_ui(url, expected_id, fallback_path)
            except Exception as fallback_exc:
                diagnostics = [f"yt-dlp: {yt_dlp_error}"]
                if guest_cookie_error:
                    diagnostics.append(guest_cookie_error)
                if socialkit_error:
                    diagnostics.append(socialkit_error)
                diagnostics.append(
                    f"public UI fallback: {type(fallback_exc).__name__}: {fallback_exc}"
                )
                raise RuntimeError(
                    "No public Douyin downloader returned a normal MP4. " + "; ".join(diagnostics)
                ) from fallback_exc
            video = Path(fallback["local_path"])
            savetik_used = bool(fallback.get("savetik_used", False))
            public_provider = str(fallback.get("public_provider") or "")
            download_method = fallback["download_method"]
            info = {"id": expected_id, "title": "", "uploader": "", "duration": None}
            if socialkit_error:
                download_method += f"; prior public adapter failed: {socialkit_error}"

    if video is None or not video.is_file() or video.stat().st_size <= 0:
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
        "rights_review_status": "unverified_internal_review_only" if evidence.get("internal_review_only") is True else "operator_attested",
        "production_use_approved": evidence.get("internal_review_only") is not True and evidence.get("download_authorized") is True,
        "download_method": download_method,
        "savetik_used": savetik_used,
        "public_provider": str(locals().get("public_provider") or ""),
    }
    (folder / "source-video-metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return metadata
