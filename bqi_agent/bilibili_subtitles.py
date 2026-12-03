from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


_BVID_RE = re.compile(r"(?<![A-Za-z0-9])BV[0-9A-Za-z]{10}(?![A-Za-z0-9])")
_API_ROOT = "https://api.bilibili.com"
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; BQI-Agent/0.2; public subtitle availability check)",
    "Referer": "https://www.bilibili.com/",
    "Accept": "application/json",
}


def _is_bilibili_video_url(value: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(str(value or "").strip())
        host = (parsed.hostname or "").lower().rstrip(".")
        return (
            parsed.scheme == "https"
            and (host == "bilibili.com" or host.endswith(".bilibili.com"))
            and not parsed.username
            and not parsed.password
        )
    except ValueError:
        return False


def _http_error_status(exc: Exception, fallback: str) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 412:
            return "endpoint_blocked_http_412"
        if exc.code == 429:
            return "rate_limited"
        if exc.code in {401, 403}:
            return "access_denied"
    return fallback


def _get_json(url: str, timeout: int = 15) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(2_000_000)
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Bilibili API returned a non-object response")
    return value


def _subtitle_url_is_public_cdn(value: str) -> str:
    value = str(value or "").strip()
    if value.startswith("//"):
        value = "https:" + value
    parsed = urllib.parse.urlparse(value)
    host = (parsed.hostname or "").lower()
    allowed = host.endswith(".hdslb.com") or host == "hdslb.com" or host.endswith(".bilibili.com")
    if parsed.scheme != "https" or not allowed or parsed.username or parsed.password:
        raise ValueError("Subtitle URL is not on an approved HTTPS Bilibili subtitle CDN")
    return value


def fetch_bilibili_public_subtitles(video_url: str, *, timeout: int = 15) -> dict[str, Any]:
    """Fetch publicly exposed subtitle metadata/cues only; never logs in or bypasses access controls.

    Captions are source material, not proof of translation accuracy, editorial verification,
    permission to reuse footage, or permission to republish the underlying work.
    """
    if not _is_bilibili_video_url(video_url):
        return {"status": "invalid_video_url", "platform": "Bilibili", "content_verified": False, "rights_verified": False}
    parsed_video_url = urllib.parse.urlsplit(str(video_url).strip())
    match = _BVID_RE.search(parsed_video_url.path)
    if not match:
        return {"status": "invalid_video_url", "platform": "Bilibili", "content_verified": False, "rights_verified": False}
    bvid = match.group(0)
    view_url = f"{_API_ROOT}/x/web-interface/view?{urllib.parse.urlencode({'bvid': bvid})}"
    try:
        view = _get_json(view_url, timeout)
    except Exception as exc:
        return {"status": _http_error_status(exc, "metadata_unavailable"), "bvid": bvid, "error": f"{type(exc).__name__}: {exc}", "content_verified": False, "rights_verified": False}
    if view.get("code") != 0:
        return {"status": "metadata_unavailable", "bvid": bvid, "api_code": view.get("code"), "content_verified": False, "rights_verified": False}
    data = view.get("data") or {}
    pages = data.get("pages") or []
    cid = (pages[0].get("cid") if pages and isinstance(pages[0], dict) else None) or data.get("cid")
    if not cid:
        return {"status": "missing_cid", "bvid": bvid, "content_verified": False, "rights_verified": False}

    player_url = f"{_API_ROOT}/x/player/v2?{urllib.parse.urlencode({'bvid': bvid, 'cid': cid})}"
    try:
        player = _get_json(player_url, timeout)
    except Exception as exc:
        return {"status": _http_error_status(exc, "subtitle_metadata_unavailable"), "bvid": bvid, "error": f"{type(exc).__name__}: {exc}", "content_verified": False, "rights_verified": False}
    if player.get("code") != 0:
        return {"status": "subtitle_metadata_unavailable", "bvid": bvid, "api_code": player.get("code"), "content_verified": False, "rights_verified": False}
    player_data = player.get("data") or {}
    subtitle = player_data.get("subtitle") or {}
    tracks = subtitle.get("subtitles") or []
    if not tracks:
        status = "login_required" if player_data.get("need_login_subtitle") else "no_public_subtitles"
        return {
            "status": status, "bvid": bvid, "cid": cid,
            "title": str(data.get("title") or "")[:300],
            "track_count": 0, "cue_count": 0,
            "content_verified": False, "rights_verified": False,
        }

    parsed_tracks = []
    total_cues = 0
    for track in tracks[:5]:
        if not isinstance(track, dict):
            continue
        try:
            subtitle_url = _subtitle_url_is_public_cdn(track.get("subtitle_url", ""))
            request = urllib.request.Request(subtitle_url, headers={"User-Agent": _HEADERS["User-Agent"], "Referer": "https://www.bilibili.com/"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read(2_000_000)
            payload = json.loads(raw.decode("utf-8"))
            body = payload.get("body") if isinstance(payload, dict) else None
            if not isinstance(body, list):
                continue
            cues = []
            for cue in body[:2000]:
                if not isinstance(cue, dict):
                    continue
                try:
                    start = float(cue.get("from", 0))
                    end = float(cue.get("to", 0))
                except (TypeError, ValueError):
                    continue
                content = str(cue.get("content") or "").strip()
                if start >= 0 and end > start and content:
                    cues.append({"start": start, "end": end, "text": content[:1000]})
            cues.sort(key=lambda x: (x["start"], x["end"]))
            if cues:
                parsed_tracks.append({
                    "language": str(track.get("lan") or ""),
                    "language_name": str(track.get("lan_doc") or ""),
                    "cue_count": len(cues),
                    "coverage_seconds": round(max(x["end"] for x in cues), 2),
                    "cues": cues,
                })
                total_cues += len(cues)
        except Exception:
            # A single unavailable track does not trigger login, cookie, or anti-bot workarounds.
            continue

    if not parsed_tracks:
        return {
            "status": "tracks_listed_but_unavailable",
            "bvid": bvid, "cid": cid, "track_count": len(tracks),
            "cue_count": 0, "content_verified": False, "rights_verified": False,
        }
    return {
        "status": "public_subtitles_retrieved",
        "bvid": bvid,
        "cid": cid,
        "title": str(data.get("title") or "")[:300],
        "track_count": len(parsed_tracks),
        "cue_count": total_cues,
        "tracks": parsed_tracks,
        "content_verified": False,
        "rights_verified": False,
        "notice": "Phụ đề công khai chỉ là dữ liệu nguồn thô; chưa xác minh ngữ nghĩa, người nói hoặc quyền tái sử dụng.",
    }
