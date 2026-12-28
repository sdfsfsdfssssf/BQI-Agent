"""Multi-source public discovery for Chinese-entertainment editorial research.
Trend and news signals are kept distinct; this module never downloads/reposts media.
"""
from __future__ import annotations
import re
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus
from datetime import datetime, timezone

def _google_news_feed(label: str, query: str) -> tuple[str, str, str]:
    encoded = quote_plus(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=vi&gl=VN&ceid=VN%3Avi"
    return (label, url, "news_coverage")


FEEDS = (
    ("Google Trends RSS — Vietnam", "https://trends.google.com/trending/rss?geo=VN", "trend_signal"),
    _google_news_feed(
        "Google News — Chinese short dramas",
        '"phim ngắn Trung Quốc" OR "phim dọc Trung Quốc" OR "drama ngắn Trung Quốc" OR "phim Hoa ngữ"',
    ),
    _google_news_feed(
        "Google News — Chinese animation",
        'donghua OR "hoạt hình Trung Quốc" OR manhua OR "anime Trung Quốc"',
    ),
    _google_news_feed(
        "Google News — Chinese comedy",
        '"tiểu phẩm Trung Quốc" OR "hài Trung Quốc" OR "hài Hoa ngữ" OR "video hài Trung Quốc"',
    ),
)
KEYWORDS = (
    "trung quốc", "phim trung quốc", "phim hoa ngữ", "hoa ngữ", "cổ trang",
    "ngôn tình", "xuyên không", "tổng tài", "hoạt hình trung quốc",
    "hoạt hình", "donghua", "anime", "c-drama", "cdrama", "chinese drama",
    "phim ngắn", "phim dọc", "drama ngắn", "short drama", "mini drama",
    "tiểu phẩm", "tiểu phẩm trung quốc", "hài trung quốc", "hài hoa ngữ",
    "douyin", "truyện tranh", "manhua",
)
EXCLUDED_KEYWORDS = (
    "bóng đá", "bong da", "thể thao", "the thao", "world cup", "football", "soccer", "basketball",
    "chính trị", "chinh tri", "bầu cử", "bau cu", "election", "politics", "quốc hội", "quoc hoi",
    "tôn giáo", "ton giao", "phật giáo", "phat giao", "christianity", "religion",
    "công nghệ", "cong nghe", "điện thoại", "dien thoai", "smartphone", "laptop",
    "phần mềm", "phan mem", "software", "cybersecurity", "blockchain", "cryptocurrency",
)

def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()

def _fold(value: str) -> str:
    normalized = unicodedata.normalize("NFD", (value or "").casefold())
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")

def match_keywords(title: str) -> list[str]:
    folded_title = _fold(title)
    return [word for word in KEYWORDS if _fold(word) in folded_title]

def is_excluded(title: str) -> list[str]:
    folded_title = _fold(title)
    return [word for word in EXCLUDED_KEYWORDS if _fold(word) in folded_title]

def _read_feed(url: str, source: str, limit: int, signal_type: str = "trend_signal") -> list[dict]:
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
        if not title or not link or is_excluded(title):
            continue
        matched = match_keywords(title)
        if not matched:
            continue
        found.append({
            "title": title, "source": source, "signal_type": signal_type, "url": link,
            "published_at": published or None,
            "approx_traffic_label": traffic or None,
            "matched_terms": matched,
            "excluded_terms": [],
            "relevance_score": min(100, 25 * len(matched)),
            "rights_status": "research_only_no_media_rights_granted",
        })
        if len(found) >= limit:
            break
    return found

def discover_trends(limit: int = 30) -> dict:
    safe_limit = max(1, min(int(limit), 50))
    candidates, errors, source_counts = [], [], {}
    seen = set()
    for source, url, signal_type in FEEDS:
        try:
            items = _read_feed(url, source, safe_limit, signal_type)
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
        "scope": "Chinese entertainment discovery using public trend and news signals",
        "excluded_categories": ["sports", "politics", "religion", "technology"],
        "candidate_count": len(candidates), "candidates": candidates,
        "limitations": [
            "Google Trends is a search-interest signal, not proof of TikTok demand or trend velocity.",
            "Google News results indicate editorial/news coverage, not a measured viral trend.",
            "Keyword filters can miss relevant titles, slang, and platform-native trends.",
            "A trend phrase or news article is not a verified media title or evidence that footage is licensed.",
            "No media is downloaded, copied, or cleared for publication.",
            "No trend is claimed when public sources have no matching item.",
        ],
    }
