from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bqi_agent.source_downloader import download_source_video

def _is_douyin_host(host: str) -> bool:
    """Accept the apex domain and genuine Douyin subdomains, not lookalike suffixes."""
    return host == "douyin.com" or host.endswith(".douyin.com")
DOUYIN_APP_PLACEHOLDER_TEXT = (
    "请前往抖音app观看",
    "当前app不支持播放本视频",
    "请前往抖音app搜索后继续观看",
)


def validate_input(label: str, url: str, video_id: str, rights_confirmed: bool, basis: str, review_only: bool = False) -> dict:
    value = str(url or "").strip()
    identifier = str(video_id or "").strip()
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"{label}: URL Douyin không hợp lệ.") from exc
    if parsed.scheme.lower() != "https":
        raise ValueError(f"{label}: URL phải dùng HTTPS (scheme={parsed.scheme!r}).")
    if not _is_douyin_host(host):
        raise ValueError(f"{label}: chỉ nhận HTTPS Douyin; host không thuộc tên miền chính thức (host={host!r}, url={value!r}).")
    if parsed.username is not None or parsed.password is not None or port is not None or parsed.fragment:
        raise ValueError(
            f"{label}: URL không được chứa userinfo, cổng tùy chỉnh hoặc fragment "
            f"(userinfo={parsed.username is not None or parsed.password is not None}, port={port!r}, fragment={parsed.fragment!r})."
        )
    if not re.fullmatch(r"\d{8,30}", identifier):
        raise ValueError(f"{label}: video ID phải gồm 8–30 chữ số.")
    match = re.search(r"/video/(\d{8,30})(?:/|$)", parsed.path)
    query_id = (parse_qs(parsed.query).get("modal_id") or [""])[0]
    embedded_id = match.group(1) if match else query_id
    if embedded_id and embedded_id != identifier:
        raise ValueError(f"{label}: video ID không khớp URL.")
    if query_id and not re.fullmatch(r"\d{8,30}", query_id):
        raise ValueError(f"{label}: modal_id trong URL không hợp lệ.")
    if review_only:
        return {
            "source_url": value, "platform": "Douyin", "source_video_id": identifier,
            "download_authorized": False, "internal_review_only": True,
            "download_authorization_basis": "operator-instructed internal review only; creator reuse rights unverified; no publication",
        }
    if rights_confirmed is not True:
        raise ValueError(f"{label}: cần xác nhận có quyền tải và tái sử dụng trước khi tải.")
    if len(str(basis or "").strip()) < 8:
        raise ValueError(f"{label}: cần ghi căn cứ quyền tải/tái sử dụng cụ thể.")
    return {
        "source_url": value, "platform": "Douyin", "source_video_id": identifier,
        "download_authorized": True, "internal_review_only": False,
        "download_authorization_basis": str(basis).strip(),
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_playable_douyin_content(path: Path) -> dict:
    """Reject invalid MP4s and Douyin app-only placeholder clips masquerading as source footage."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    )
    metadata = json.loads(probe.stdout or "{}")
    streams = metadata.get("streams", [])
    if not any(item.get("codec_type") == "video" for item in streams if isinstance(item, dict)):
        raise ValueError("Tệp MP4 không có luồng hình ảnh.")
    duration = float((metadata.get("format") or {}).get("duration") or 0)
    if duration <= 0:
        raise ValueError("Không xác định được thời lượng video hợp lệ.")

    ocr_status = "not_available"
    if shutil.which("tesseract"):
        frame = path.with_name(path.stem + "-source-check.jpg")
        try:
            subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss",
                 f"{min(1.0, duration / 2):.3f}", "-i", str(path),
                 "-frames:v", "1", str(frame)],
                check=True, capture_output=True, text=True,
            )
            ocr = subprocess.run(
                ["tesseract", str(frame), "stdout", "-l", "chi_sim+eng"],
                check=True, capture_output=True, text=True, timeout=30,
            )
            normalized = re.sub(r"\s+", "", ocr.stdout).casefold()
            ocr_status = "checked"
            if any(re.sub(r"\s+", "", phrase).casefold() in normalized for phrase in DOUYIN_APP_PLACEHOLDER_TEXT):
                raise ValueError("Tệp tải về chỉ là màn hình yêu cầu mở Douyin App, không phải footage gốc; đã loại.")
        finally:
            frame.unlink(missing_ok=True)
    return {"duration_seconds": round(duration, 3), "placeholder_ocr": ocr_status}


def ingest_pair(args: argparse.Namespace) -> dict:
    long = validate_input("Video dài", args.long_url, args.long_id, args.rights_confirmed, args.long_rights_basis, getattr(args, "review_only", False))
    short = validate_input("Short", args.short_url, args.short_id, args.rights_confirmed, args.short_rights_basis, getattr(args, "review_only", False))
    if long["source_video_id"] == short["source_video_id"] or long["source_url"].rstrip("/").casefold() == short["source_url"].rstrip("/").casefold():
        raise ValueError("Video dài và Short phải là hai video Douyin khác nhau.")

    root = Path(args.output_dir)
    root.mkdir(parents=True, exist_ok=True)
    assets = []
    failures = []
    for label, evidence, filename in (("long", long, "long.mp4"), ("short", short, "short.mp4")):
        work = root / f".download-{label}"
        destination = root / filename
        destination.unlink(missing_ok=True)
        try:
            result = download_source_video(evidence, work)
            returned_id = str(result.get("video_id") or "").strip()
            if returned_id != evidence["source_video_id"]:
                raise ValueError(
                    f"ID Douyin trả về ({returned_id or 'missing'}) không khớp ID yêu cầu "
                    f"({evidence['source_video_id']}); từ chối tệp."
                )
            source = Path(result["local_path"])
            if not source.is_file() or source.stat().st_size <= 0:
                raise ValueError("Không tạo ra tệp video hợp lệ.")
            quality = validate_playable_douyin_content(source)
            shutil.copy2(source, destination)
            assets.append({
                "format": label, "platform": "Douyin", "source_url": evidence["source_url"],
                "source_video_id": evidence["source_video_id"], "filename": filename,
                "size_bytes": destination.stat().st_size, "sha256": sha256_file(destination),
                "duration_seconds": quality["duration_seconds"],
                "placeholder_ocr": quality["placeholder_ocr"],
                "download_method": result.get("download_method"),
                "download_authorization_basis": evidence["download_authorization_basis"],
                "rights_review_status": result.get("rights_review_status", "unknown"),
                "production_use_approved": result.get("production_use_approved", False),
                "status": "downloaded",
            })
        except Exception as exc:
            destination.unlink(missing_ok=True)
            failures.append({"format": label, "source_video_id": evidence["source_video_id"],
                             "source_url": evidence["source_url"], "status": "failed",
                             "error": f"{type(exc).__name__}: {exc}"})
            print(f"[WARN] {label}: nguồn này thất bại; vẫn tiếp tục nguồn còn lại: {exc}", file=sys.stderr)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    if len(assets) == 2 and assets[0]["sha256"] == assets[1]["sha256"]:
        for asset in assets:
            (root / asset["filename"]).unlink(missing_ok=True)
        assets = []
        failures.append({"format": "pair", "status": "failed",
                         "error": "Hai URL trả về cùng nội dung tệp; đã loại cả hai."})

    status = "downloaded_two_distinct_sources" if len(assets) == 2 else ("partial" if assets else "failed")
    manifest = {
        "version": 3, "source_policy": "douyin_only", "status": status,
        "rights_confirmation": "not_confirmed_internal_review_only" if getattr(args, "review_only", False) else "operator_attested_for_this_manual_run",
        "production_use_approved": not getattr(args, "review_only", False) and len(assets) == 2,
        "assets": assets, "failures": failures,
        "notice": "Tải thành công không thay thế việc kiểm tra nội dung, giấy phép, quyền âm thanh/hình ảnh hoặc duyệt biên tập.",
    }
    (root / "douyin-intake-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Download two distinct public Douyin videos only.")
    parser.add_argument("--long-url", required=True)
    parser.add_argument("--long-id", required=True)
    parser.add_argument("--short-url", required=True)
    parser.add_argument("--short-id", required=True)
    parser.add_argument("--rights-confirmed", action="store_true")
    parser.add_argument("--review-only", action="store_true", help="Download for private review only; creator reuse rights remain unverified and production/publication are blocked.")
    parser.add_argument("--long-rights-basis", default="")
    parser.add_argument("--short-rights-basis", default="")
    parser.add_argument("--output-dir", default="source-intake")
    args = parser.parse_args()
    manifest = ingest_pair(args)
    return 0 if manifest.get("assets") else 1


if __name__ == "__main__":
    raise SystemExit(main())
