"""Public trend discovery using Google Trends RSS; research only, never downloads/reposts media."""
from __future__ import annotations
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEEDS = (("Google Trends RSS — Vietnam", "https://trends.google.com/trending/rss?geo=VN"),)
KEYWORDS = (
    "trung quốc", "phim", "drama", "cổ trang", "ngôn tình", "hoạt hình",
    "anime", "trailer", "diễn viên", "giải trí", "show", "hài", "douyin",
    "tiểu phẩm", "phim ngắn", "hoạt hình trung quốc", "c-drama", "chinese drama",
)

def _clean(value: str) -> str:
    return re.sub(r"\\s+", " ", value or "").strip()

def _read_feed(url: str, source: str, limit: int) -> list[dict]:
    request = urllib.request.Request(url, headers={"User-Agent": "BQI-P11-ResearchBot/1.0"})
    with urllib.request.urlopen(request, timeout=12) as response:
        raw = response.read(2_000_000)
    root = ET.fromstring(raw)
    found = []
    for node in root.findall("./channel/item"):
        title = _clean(node.findtext("title"))
        link = _clean(node.findtext("link"))
        published = _clean(node.findtext("pubDate"))
        traffic = _clean(node.findtext("{https://trends.google.com/trending/rss}approx_traffic"))
        if not title or not link:
            continue
        matched = [word for word in KEYWORDS if word in title.casefold()]
        if not matched:
            continue
        found.append({
            "title": title, "source": source, "url": link,
            "published_at": published or None,
            "approx_traffic_label": traffic or None,
            "matched_terms": matched,
            "rights_status": "research_only_no_media_rights_granted",
        })
        if len(found) >= limit:
            break
    return found

def discover_trends(limit: int = 30) -> dict:
    safe_limit = max(1, min(int(limit), 50))
    candidates = []
    errors = []
    source_counts = {}
    seen = set()
    for source, url in FEEDS:
        try:
            items = _read_feed(url, source, safe_limit)
            source_counts[source] = len(items)
            for item in items:
                key = item["url"].casefold()
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(item)
                if len(candidates) >= safe_limit:
                    break
        except Exception as exc:
            errors.append({"source": source, "error": type(exc).__name__})
    available = len(source_counts)
    return {
        "status": "completed" if available else "source_unavailable",
        "sources_checked": len(FEEDS), "sources_available": available,
        "source_counts": source_counts, "source_errors": errors,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "market": "VN",
        "scope": "Chinese entertainment keyword-filtered public trend discovery",
        "candidate_count": len(candidates), "candidates": candidates,
        "limitations": [
            "Google Trends RSS is a discovery signal, not proof of audience demand or trend velocity.",
            "A keyword filter can miss relevant Chinese titles, slang, and platform-native trends.",
            "No media is downloaded, copied, or cleared for publication.",
            "No trend is claimed when the public feed has no matching item.",
        ],
    }
