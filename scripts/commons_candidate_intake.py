#!/usr/bin/env python3
"""Download selected open-license Commons candidates for human review only.

This intake never marks a source content-verified or rights-approved. It records
technical metadata, SHA-256 and contact sheets for a human reviewer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "research" / "open_licensed_chinese_media_2026-12-14.json"
OUT = ROOT / "commons-intake"
MAX_BYTES = 1_000_000_000
ALLOWED_LICENSES = {
    "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
}


def validate_candidate(item: dict) -> tuple[str, str]:
    if item.get("license") not in ALLOWED_LICENSES or item.get("license_url") != ALLOWED_LICENSES[item.get("license")]:
        raise ValueError(f"{item.get('id')}: unsupported or mismatched license")
    if not item.get("creator") or not item.get("required_attribution"):
        raise ValueError(f"{item.get('id')}: creator/attribution missing")
    page = urlsplit(str(item.get("commons_file_page", "")))
    media = urlsplit(str(item.get("media_download_url", "")))
    if (page.scheme != "https" or page.hostname != "commons.wikimedia.org"
            or not page.path.startswith("/wiki/File:") or page.username or page.password
            or page.port or page.fragment):
        raise ValueError(f"{item.get('id')}: invalid Commons file page")
    if (media.scheme != "https" or media.hostname != "upload.wikimedia.org"
            or not media.path.lower().endswith((".webm", ".mp4", ".mov", ".mkv"))
            or media.username or media.password or media.port or media.fragment):
        raise ValueError(f"{item.get('id')}: media URL is outside the Wikimedia upload host")
    return item["commons_file_page"], item["media_download_url"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path) -> None:
    request = urllib.request.Request(url + ("&" if "?" in url else "?") + "download",
                                    headers={"User-Agent": "BQI-Agent/1.0 (open media intake)"})
    total = 0
    with urllib.request.urlopen(request, timeout=90) as response:
        final = urlsplit(response.geturl())
        if final.scheme != "https" or final.hostname != "upload.wikimedia.org":
            raise ValueError("Redirect left upload.wikimedia.org; refusing download")
        with target.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError("Media exceeds 1 GB safety limit")
                output.write(chunk)
    if total == 0:
        target.unlink(missing_ok=True)
        raise ValueError("Empty media response")


def inspect_video(video: Path, folder: Path) -> dict:
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video)],
        check=True, capture_output=True, text=True,
    )
    info = json.loads(probe.stdout)
    video_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})
    duration = float(info.get("format", {}).get("duration", 0) or 0)
    contact_sheet = folder / "contact-sheet.jpg"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video),
         "-vf", "fps=1/30,scale=480:-1,tile=3x2", "-frames:v", "1", str(contact_sheet)],
        check=True, capture_output=True, text=True,
    )
    return {
        "duration_seconds": duration,
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "video_codec": video_stream.get("codec_name"),
        "audio_codec": audio_stream.get("codec_name"),
        "file_size_bytes": video.stat().st_size,
        "sha256": sha256(video),
        "contact_sheet": str(contact_sheet.relative_to(ROOT)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-ids", default="commons-hutong-meow-2014,commons-paper-cut-new-year-2021")
    args = parser.parse_args()
    selected = {x.strip() for x in args.candidate_ids.split(",") if x.strip()}
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    items = [x for x in catalog.get("candidates", []) if x.get("id") in selected]
    if {x.get("id") for x in items} != selected:
        raise SystemExit("One or more candidate IDs were not found in the catalog")
    OUT.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "technical_intake_complete_human_review_required",
        "rights_approved": False,
        "content_verified": False,
        "candidates": [],
    }
    for item in items:
        page, media = validate_candidate(item)
        folder = OUT / item["id"]
        folder.mkdir(parents=True, exist_ok=True)
        filename = Path(urlsplit(media).path).name
        video = folder / filename
        download(media, video)
        technical = inspect_video(video, folder)
        record = {
            "candidate_id": item["id"],
            "title": item["title"],
            "source_page": page,
            "media_url": media,
            "license": item["license"],
            "license_url": item["license_url"],
            "creator": item["creator"],
            "attribution": item["required_attribution"],
            "technical": technical,
            "full_playback_reviewed": False,
            "third_party_elements_reviewed": False,
            "territory_review_completed": False,
            "human_rights_review_approved": False,
            "content_verified": False,
            "decision": "pending_human_review",
        }
        (folder / "intake-report.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report["candidates"].append(record)
        print(f"INTAKE {item['id']}: {technical['file_size_bytes']} bytes SHA256={technical['sha256']}")
    (OUT / "intake-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Human review is still required. No content or rights approval was granted.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
