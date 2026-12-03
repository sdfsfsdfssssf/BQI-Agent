from __future__ import annotations

import json
import os
import re
import hashlib
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PIXABAY_ENDPOINT = "https://pixabay.com/api/videos/"
PIXABAY_LICENSE = "Pixabay Content License"


def _request_json(url: str, timeout: int = 30) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "BQI-Agent/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(5_000_000).decode("utf-8"))


def search_pixabay_videos(query: str, api_key: str | None = None, per_page: int = 12) -> list[dict[str, Any]]:
    """Search real stock footage through Pixabay's official API; never scrape social platforms."""
    key = api_key or os.environ.get("PIXABAY_API_KEY")
    if not key:
        raise RuntimeError("Thiếu PIXABAY_API_KEY. Tạo khóa API miễn phí tại pixabay.com/api/docs.")
    if not query.strip():
        raise ValueError("Từ khóa tìm video không được để trống.")
    params = urllib.parse.urlencode({
        "key": key, "q": query[:100], "video_type": "film",
        "safesearch": "true", "per_page": max(3, min(int(per_page), 20)),
        "order": "popular", "lang": "en",
    })
    cache_dir = Path(os.environ.get("BQI_STOCK_CACHE_DIR", "output/stock-cache"))
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_key = hashlib.sha256(query.strip().casefold().encode("utf-8")).hexdigest()
    cache_file = cache_dir / f"{cache_key}.json"
    if cache_file.is_file() and time.time() - cache_file.stat().st_mtime < 86400:
        return json.loads(cache_file.read_text(encoding="utf-8"))
    payload = _request_json(f"{PIXABAY_ENDPOINT}?{params}")
    results = []
    for hit in payload.get("hits", []):
        variants = hit.get("videos") or {}
        rendition = variants.get("medium") or variants.get("small") or variants.get("large") or {}
        url = rendition.get("url")
        if not url:
            continue
        results.append({
            "provider": "Pixabay",
            "provider_video_id": str(hit.get("id", "")),
            "source_url": str(hit.get("pageURL", "")),
            "download_url": str(url),
            "creator": str(hit.get("user", "")),
            "creator_profile": f"https://pixabay.com/users/{hit.get('user', '')}-{hit.get('user_id', '')}/",
            "license": PIXABAY_LICENSE,
            "license_url": "https://pixabay.com/service/license-summary/",
            "width": int(rendition.get("width", 0) or 0),
            "height": int(rendition.get("height", 0) or 0),
            "duration_seconds": int(hit.get("duration", 0) or 0),
            "tags": str(hit.get("tags", "")),
            # Provider license metadata is recorded; content-specific releases/clearances
            # have NOT been verified and therefore must never be marked permission_verified.
            "permission_verified": False,
            "status": "provider_license_recorded_subject_to_content_specific_restrictions",
        })
    cache_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results



def search_pexels_videos(query: str, api_key: str | None = None, per_page: int = 12) -> list[dict[str, Any]]:
    """Search Pexels' official video API as a second licensed-stock provider."""
    key = api_key or os.environ.get("PEXELS_API_KEY")
    if not key:
        raise RuntimeError("Thiếu PEXELS_API_KEY; Pexels fallback chưa được cấu hình.")
    if not query.strip():
        raise ValueError("Từ khóa tìm video không được để trống.")
    params = urllib.parse.urlencode({"query": query[:100], "per_page": max(3, min(int(per_page), 20))})
    request = urllib.request.Request(
        f"https://api.pexels.com/videos/search?{params}",
        headers={"Authorization": key, "User-Agent": "BQI-Agent/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read(5_000_000).decode("utf-8"))
    results = []
    for hit in payload.get("videos", []):
        files = hit.get("video_files") or []
        files = sorted(
            [item for item in files if str(item.get("link", "")).startswith("https://")],
            key=lambda item: (int(item.get("width") or 0), int(item.get("height") or 0)),
            reverse=True,
        )
        if not files:
            continue
        file = files[0]
        user = hit.get("user") or {}
        results.append({
            "provider": "Pexels",
            "provider_video_id": str(hit.get("id", "")),
            "source_url": str(hit.get("url", "")),
            "download_url": str(file.get("link", "")),
            "creator": str(user.get("name", "")),
            "creator_profile": str(user.get("url", "")),
            "license": "Pexels License",
            "license_url": "https://www.pexels.com/license/",
            "width": int(file.get("width") or 0),
            "height": int(file.get("height") or 0),
            "duration_seconds": int(hit.get("duration") or 0),
            "tags": query,
            "permission_verified": False,
            "status": "provider_license_recorded_subject_to_content_specific_restrictions",
        })
    return results


def search_stock_videos(
    query: str, per_page: int = 12, pixabay_api_key: str | None = None,
    pexels_api_key: str | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Try Pixabay first, then Pexels; isolate provider failures and preserve diagnostics."""
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    providers = (
        ("Pixabay", lambda: search_pixabay_videos(query, api_key=pixabay_api_key, per_page=per_page)),
        ("Pexels", lambda: search_pexels_videos(query, api_key=pexels_api_key, per_page=per_page)),
    )
    for name, searcher in providers:
        try:
            found = searcher()
            if found:
                results.extend(found)
                # Keep a second provider's candidates available if the first returns too few.
                if len(results) >= 3:
                    break
        except Exception as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
    return results, errors


def download_stock_video(asset: dict[str, Any], output_path: str | Path, max_bytes: int = 80_000_000) -> Path:
    """Download one API-returned clip with size/type checks and source metadata retained."""
    url = str(asset.get("download_url", ""))
    if not url.startswith("https://") or asset.get("provider") not in {"Pixabay", "Pexels"}:
        raise ValueError("Chỉ chấp nhận HTTPS download URL từ Pixabay hoặc Pexels API.")
    host = urllib.parse.urlsplit(url).hostname or ""
    if not (host == "pixabay.com" or host.endswith(".pixabay.com") or host == "pexels.com" or host.endswith(".pexels.com")):
        raise ValueError("Tên miền tải footage không thuộc nhà cung cấp được hỗ trợ.")
    request = urllib.request.Request(url, headers={"User-Agent": "BQI-Agent/1.0"})
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with urllib.request.urlopen(request, timeout=90) as response, output.open("wb") as target:
        content_type = response.headers.get("Content-Type", "").lower()
        if "video/" not in content_type and "octet-stream" not in content_type:
            raise ValueError(f"Pixabay trả về loại nội dung không phải video: {content_type}")
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError("Video vượt giới hạn dung lượng tải xuống.")
            target.write(chunk)
    if total == 0:
        output.unlink(missing_ok=True)
        raise RuntimeError("Tệp video tải xuống rỗng.")
    asset["local_path"] = str(output)
    asset["downloaded_bytes"] = total
    return output


def scene_search_query(scene: dict[str, Any], topic: str = "") -> str:
    """Convert Vietnamese scene descriptions into conservative stock-footage search hints."""
    source = f"{topic} {scene.get('visual', '')} {scene.get('narration', '')} {scene.get('dialogue', '')}".casefold()
    group_cooking = any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", source, flags=re.UNICODE) for word in ("bạn bè", "nhóm bạn", "hội bạn"))
    cooking = any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", source, flags=re.UNICODE) for word in ("nấu ăn", "bếp", "đồ ăn", "món ăn"))
    if group_cooking and cooking:
        return "friends cooking together funny"
    mappings = [
        (("nấu ăn", "bếp", "đồ ăn", "bánh", "nhà hàng", "món ăn"), "people cooking food kitchen"),
        (("hát", "karaoke", "ca sĩ", "âm nhạc", "biểu diễn"), "people singing music performance"),
        (("trò chơi", "game", "thử thách", "đố vui"), "people playing games challenge"),
        (("tiệc", "sinh nhật", "bất ngờ", "lễ hội", "sự kiện"), "birthday celebration party crowd"),
        (("hẹn hò", "tình yêu", "crush", "cặp đôi"), "couple romantic date"),
        (("nhảy", "múa", "vũ đạo"), "people dancing choreography"),
        (("bạn bè", "hội bạn", "nhóm", "tình bạn"), "friends talking laughing together"),
        (("điện thoại", "smartphone", "ứng dụng", "mạng xã hội", "livestream"), "person using smartphone social media"),
        (("máy tính", "laptop", "công nghệ", "trí tuệ nhân tạo", "robot"), "computer technology artificial intelligence"),
        (("văn phòng", "công việc", "đi làm", "họp", "nhân viên"), "modern office people working meeting"),
        (("trường học", "sinh viên", "học sinh", "lớp học", "thi cử"), "students studying classroom school"),
        (("du lịch", "sân bay", "máy bay", "khách sạn", "đường phố"), "travel city airport people walking"),
        (("xe hơi", "ô tô", "xe máy", "giao thông", "tàu điện"), "urban traffic cars public transportation"),
        (("bóng đá", "bóng rổ", "thể thao", "thi đấu", "vận động viên"), "sports people playing football basketball"),
        (("mua sắm", "cửa hàng", "thời trang", "quần áo", "mỹ phẩm"), "shopping fashion retail store"),
        (("tiền bạc", "kinh doanh", "đầu tư", "thị trường", "tài chính"), "business finance stock market office"),
        (("bệnh viện", "bác sĩ", "điều dưỡng", "sức khỏe", "y tế"), "hospital doctor healthcare medical"),
        (("thiên nhiên", "núi", "biển", "rừng", "thời tiết"), "nature landscape ocean forest"),
    ]
    for needles, query in mappings:
        # Match whole Vietnamese words/phrases only: e.g. "hát" must not
        # match inside "phát hiện", which otherwise selects karaoke footage.
        if any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", source, flags=re.UNICODE) for word in needles):
            return query
    # Fail closed rather than filling an unknown scene with generic, unrelated footage.
    return ""



def create_stock_footage_package(
    scenes: list[dict[str, Any]], output_dir: str | Path, topic: str = "",
    api_key: str | None = None, clips_per_scene: int = 1,
) -> dict[str, Any]:
    """Build a multi-provider footage manifest; unmatched scenes stay blocked."""
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    manifest_assets: list[dict[str, Any]] = []
    provider_errors: list[str] = []
    for index, scene in enumerate(scenes, start=1):
        query = scene_search_query(scene, topic)
        if not query:
            continue
        candidates, errors = search_stock_videos(query, per_page=12, pixabay_api_key=api_key)
        provider_errors.extend(errors)
        chosen = None
        path = folder / f"footage-{index:02d}.mp4"
        for candidate in candidates:
            identity = f"{candidate.get('provider')}:{candidate.get('provider_video_id')}"
            if identity in used:
                continue
            try:
                download_stock_video(candidate, path)
                chosen = candidate
                used.add(identity)
                break
            except Exception as exc:
                path.unlink(missing_ok=True)
                provider_errors.append(f"{candidate.get('provider')} download scene {index}: {type(exc).__name__}: {exc}")
        if not chosen:
            continue
        chosen["scene_index"] = index
        chosen["search_query"] = query
        chosen["usage_note"] = "Licensed stock footage, not the original viral clip. Provider/license metadata retained; no separate copyright confirmation step."
        manifest_assets.append(chosen)
    providers_used = sorted({str(item.get("provider")) for item in manifest_assets})
    manifest = {
        "asset_origin": "licensed_stock_video_api",
        "provider": "multi_provider" if len(providers_used) > 1 else (providers_used[0] if providers_used else "none"),
        "providers_used": providers_used,
        "provider_errors": provider_errors,
        "third_party_media_used": bool(manifest_assets),
        "scene_count": len(scenes),
        "downloaded_count": len(manifest_assets),
        "unmatched_scene_count": max(0, len(scenes) - len(manifest_assets)),
        "files": [item["local_path"] for item in manifest_assets],
        "assets": manifest_assets,
        "status": "downloaded_copyright_confirmation_disabled" if len(manifest_assets) == len(scenes) else "incomplete_scene_coverage_blocked",
        "publishable": False,
        "note": "Pixabay is tried first and Pexels is the fallback. Provider license metadata is retained; no separate copyright confirmation gate is run. Unmatched scenes are never filled with unrelated clips.",
    }
    (folder / "stock-footage-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
