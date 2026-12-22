"""Public trend discovery using Google Trends RSS; research only, never downloads/reposts media."""
from __future__ import annotations
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

FEED_URL = "https://trends.google.com/trending/rss?geo=VN"
KEYWORDS = (
    "trung quốc", "phim", "drama", "cổ trang", "ngôn tình", "hoạt hình",
    "anime", "trailer", "diễn viên", "giải trí", "show", "hài", "douyin",
    "tiểu phẩm", "phim ngắn", "hoạt hình trung quốc"
)

def _clean(value: str) -> str:
    return re.sub(r"\\s+", " ", value or "").strip()

def discover_trends(limit: int = 30) -> dict:
    request = urllib.request.Request(FEED_URL, headers={"User-Agent": "BQI-P11-ResearchBot/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            raw = response.read(2_000_000)
        root = ET.fromstring(raw)
        items = []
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
            items.append({
                "title": title,
                "source": "Google Trends RSS — Vietnam",
                "url": link,
                "published_at": published or None,
                "approx_traffic_label": traffic or None,
                "matched_terms": matched,
                "rights_status": "research_only_no_media_rights_granted",
            })
            if len(items) >= max(1, min(int(limit), 50)):
                break
        return {
            "status": "completed",
            "source": FEED_URL,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "market": "VN",
            "scope": "Chinese entertainment keyword-filtered public trend discovery",
            "candidate_count": len(items),
            "candidates": items,
            "limitations": [
                "Google Trends RSS is a discovery signal, not proof of audience demand.",
                "A keyword filter can miss relevant Chinese titles and slang.",
                "No media is downloaded, copied, or cleared for publication.",
                "No trend is claimed when the public feed has no matching item.",
            ],
        }
    except Exception as exc:
        return {
            "status": "source_unavailable",
            "source": FEED_URL,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "candidate_count": 0,
            "candidates": [],
            "error": type(exc).__name__,
            "limitations": ["No trend data was verified; retry later."],
        }
