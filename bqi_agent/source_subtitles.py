from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

def _is_douyin_host(host: str) -> bool:
    """Accept the Douyin apex domain and genuine subdomains such as m. and jingxuan."""
    return host == "douyin.com" or host.endswith(".douyin.com")
_TIMESTAMP = re.compile(
    r"^(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})\s+-->\s+"
    r"(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)


def _allowed_public_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and _is_douyin_host((parsed.hostname or "").lower())
            and parsed.port is None
            and parsed.username is None
            and parsed.password is None
            and not parsed.fragment
        )
    except ValueError:
        return False


def _to_seconds(groups: tuple[str | None, ...]) -> float:
    hours = int(groups[0] or 0)
    minutes = int(groups[1] or 0)
    seconds = int(groups[2] or 0)
    millis = int(groups[3] or 0)
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def parse_vtt(path: str | Path, language: str) -> dict[str, Any]:
    lines = Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    cues: list[dict[str, Any]] = []
    index = 0
    while index < len(lines):
        match = _TIMESTAMP.match(lines[index].strip())
        if not match:
            index += 1
            continue
        start = _to_seconds(match.groups()[:4])
        end = _to_seconds(match.groups()[4:])
        index += 1
        text_lines: list[str] = []
        while index < len(lines) and lines[index].strip():
            line = re.sub(r"<[^>]+>", "", lines[index]).strip()
            if line and line not in text_lines:
                text_lines.append(line)
            index += 1
        text = re.sub(r"\s+", " ", " ".join(text_lines)).strip()
        if end > start and text and text not in {"♪", "[Music]", "(Music)"}:
            cues.append({"start": start, "end": end, "text": text[:1000]})
    if not cues:
        raise ValueError("Không tìm thấy cue phụ đề VTT hợp lệ.")
    return {
        "status": "public_subtitles_retrieved",
        "language": language,
        "cue_count": len(cues),
        "tracks": [{"language": language, "cue_count": len(cues), "cues": cues[:2000]}],
        "content_verified": False,
        "rights_verified": False,
        "method": "yt-dlp public subtitle track; skip_download=true; no cookies/proxy/bypass",
    }


def fetch_public_subtitles(url: str, output_dir: str | Path | None = None) -> dict[str, Any]:
    """Retrieve only publicly exposed subtitle tracks; never download the video or bypass access controls."""
    if not _allowed_public_url(str(url).strip()):
        return {"status": "invalid_video_url", "content_verified": False, "rights_verified": False}
    try:
        import yt_dlp
    except ImportError:
        return {"status": "yt_dlp_unavailable", "content_verified": False, "rights_verified": False}
    owned_temp = output_dir is None
    temp = tempfile.TemporaryDirectory(prefix="bqi-public-captions-") if owned_temp else None
    folder = Path(temp.name if temp else output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    options = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["zh-Hans", "zh-CN", "zh", "zh-Hant", "zh-TW", "en"],
        "subtitlesformat": "vtt/best",
        "outtmpl": str(folder / "captions.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
        "socket_timeout": 20,
        "retries": 0,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
        files = sorted(folder.glob("captions*.vtt"))
        if not files:
            return {
                "status": "no_public_subtitles",
                "title": str((info or {}).get("title") or "")[:300],
                "content_verified": False,
                "rights_verified": False,
            }
        selected = files[0]
        language = selected.stem.rsplit(".", 1)[-1] if "." in selected.stem else "unknown"
        result = parse_vtt(selected, language)
        result["title"] = str((info or {}).get("title") or "")[:300]
        result["video_id"] = str((info or {}).get("id") or "")
        return result
    except Exception as exc:
        return {
            "status": "public_subtitle_provider_failed",
            "error": f"{type(exc).__name__}: {exc}",
            "content_verified": False,
            "rights_verified": False,
        }
    finally:
        if temp is not None:
            temp.cleanup()
