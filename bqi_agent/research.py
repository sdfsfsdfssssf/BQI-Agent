from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

from .douyin_discovery import douyin_public_search



def google_news_rss(
    query: str,
    limit: int = 15,
    *,
    hl: str = "vi",
    gl: str = "VN",
    ceid: str = "VN:vi",
) -> list[dict[str, Any]]:
    """Read public Google News RSS metadata only; this is discovery, not source-video verification."""
    params = urllib.parse.urlencode({"q": query, "hl": hl, "gl": gl, "ceid": ceid})
    url = f"https://news.google.com/rss/search?{params}"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "BQI-Agent/0.2 (+public RSS metadata research)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read(2_000_000)
        root = ET.fromstring(payload)
    except Exception as exc:
        return [{"error": f"RSS fetch failed: {type(exc).__name__}: {exc}", "query": query}]

    items: list[dict[str, Any]] = []
    for node in root.findall("./channel/item")[:limit]:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        pub_date = (node.findtext("pubDate") or "").strip()
        source_node = node.find("source")
        source = (source_node.text or "").strip() if source_node is not None else ""
        if title and link:
            items.append({
                "title": title,
                "url": link,
                "published": pub_date,
                "source": source,
                "query": query,
                "language": hl,
                "region": gl,
                "discovery_type": "news_rss_metadata",
                "content_verified": False,
                "collected_at": datetime.now(timezone.utc).isoformat(),
            })
    return items


def _fallback_news_rss(query: str, *, hl: str = "zh-CN", gl: str = "CN", limit: int = 15) -> list[dict[str, Any]]:
    """Backup discovery provider: Bing News RSS. Metadata only."""
    params = urllib.parse.urlencode({"q": query, "format": "rss", "setlang": hl, "cc": gl})
    request = urllib.request.Request(
        f"https://www.bing.com/news/search?{params}",
        headers={"User-Agent": "BQI-Agent/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            root = ET.fromstring(response.read(2_000_000))
    except Exception as exc:
        return [{"error": f"Bing News RSS failed: {type(exc).__name__}: {exc}", "query": query}]
    items = []
    for node in root.findall("./channel/item")[:max(1, min(int(limit), 30))]:
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        if title and link.startswith("https://"):
            items.append({
                "title": html.unescape(re.sub(r"<[^>]*>", "", title)), "url": link,
                "published": node.findtext("pubDate") or "", "source": "Bing News RSS",
                "query": query, "language": hl, "region": gl,
                "discovery_type": "bing_news_rss_metadata", "content_verified": False,
                "collected_at": datetime.now(timezone.utc).isoformat(),
            })
    return items


def gdelt_news_search(query: str, *, limit: int = 15) -> list[dict[str, Any]]:
    """Second backup discovery provider: GDELT public DOC API. Metadata only."""
    params = urllib.parse.urlencode({
        "query": query, "mode": "ArtList", "format": "json",
        "maxrecords": max(1, min(int(limit), 50)), "sort": "HybridRel",
    })
    request = urllib.request.Request(
        f"https://api.gdeltproject.org/api/v2/doc/doc?{params}",
        headers={"User-Agent": "BQI-Agent/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = json.loads(response.read(3_000_000).decode("utf-8"))
    except Exception as exc:
        return [{"error": f"GDELT DOC API failed: {type(exc).__name__}: {exc}", "query": query}]
    items = []
    for row in (payload.get("articles") or [])[:max(1, min(int(limit), 50))]:
        title = str(row.get("title") or "").strip()
        link = str(row.get("url") or "").strip()
        if title and link.startswith("https://"):
            items.append({
                "title": title, "url": link, "published": str(row.get("seendate") or ""),
                "source": str(row.get("domain") or "GDELT"), "query": query,
                "language": str(row.get("language") or "unknown"), "region": "unknown",
                "discovery_type": "gdelt_article_metadata", "content_verified": False,
                "collected_at": datetime.now(timezone.utc).isoformat(),
            })
    return items


def collect_with_diagnostics(config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    seen: set[str] = set()
    diagnostics: dict[str, Any] = {"providers": {"google_news_rss": {"queries": 0, "items": 0}, "douyin": {"queries": 0, "items": 0}}, "errors": [], "empty_queries": []}
    feeds = config.get("rss_feeds")
    if not feeds:
        feeds = [{
            "query": query,
            "hl": config.get("rss_hl", "vi"),
            "gl": config.get("rss_gl", "VN"),
            "ceid": config.get("rss_ceid", "VN:vi"),
        } for query in config.get("rss_queries", [])]
    for feed in feeds:
        query = str(feed.get("query", "")).strip()
        if not query:
            continue
        diagnostics["providers"]["google_news_rss"]["queries"] += 1
        feed_items = google_news_rss(
            query,
            int(config.get("max_items_per_feed", 15)),
            hl=str(feed.get("hl", "vi")),
            gl=str(feed.get("gl", "VN")),
            ceid=str(feed.get("ceid", "VN:vi")),
        )
        valid_feed_items = [item for item in feed_items if not item.get("error")]
        diagnostics["providers"]["google_news_rss"]["items"] += len(valid_feed_items)
        if not valid_feed_items:
            diagnostics["errors"].extend(
                {"provider": "google_news_rss", "query": query, "message": item.get("error", "0 results")}
                for item in feed_items
            )
            fallback = _fallback_news_rss(
                query, hl=str(feed.get("hl", "zh-CN")), gl=str(feed.get("gl", "CN")),
                limit=int(config.get("max_items_per_feed", 15)),
            )
            valid_fallback = [item for item in fallback if not item.get("error")]
            diagnostics["providers"].setdefault("bing_news_rss", {"queries": 0, "items": 0})
            diagnostics["providers"]["bing_news_rss"]["queries"] += 1
            diagnostics["providers"]["bing_news_rss"]["items"] += len(valid_fallback)
            if not valid_fallback:
                diagnostics["errors"].extend(
                    {"provider": "bing_news_rss", "query": query, "message": item.get("error", "0 results")}
                    for item in fallback
                )
                fallback = gdelt_news_search(query, limit=int(config.get("max_items_per_feed", 15)))
                valid_fallback = [item for item in fallback if not item.get("error")]
                diagnostics["providers"].setdefault("gdelt", {"queries": 0, "items": 0})
                diagnostics["providers"]["gdelt"]["queries"] += 1
                diagnostics["providers"]["gdelt"]["items"] += len(valid_fallback)
                if not valid_fallback:
                    diagnostics["errors"].extend(
                        {"provider": "gdelt", "query": query, "message": item.get("error", "0 results")}
                        for item in fallback
                    )
            feed_items = valid_fallback
        for item in feed_items:
            if item.get("error"):
                continue
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                collected.append(item)

    # Douyin is the only default platform for source-video discovery.
    diagnostics["providers"]["douyin"] = {"queries": 0, "items": 0}
    for query in config.get("douyin_queries", []):
        query = str(query).strip()
        if not query:
            continue
        diagnostics["providers"]["douyin"]["queries"] += 1
        platform_items = douyin_public_search(query, int(config.get("max_items_per_platform_query", 10)))
        valid_platform_items = [item for item in platform_items if not item.get("error")]
        diagnostics["providers"]["douyin"]["items"] += len(valid_platform_items)
        if not valid_platform_items and not any(item.get("error") for item in platform_items):
            diagnostics["empty_queries"].append({"provider": "douyin", "query": query, "message": "Douyin trả về 0 kết quả công khai."})
        for item in platform_items:
            if item.get("error"):
                diagnostics["errors"].append({"provider": "douyin", "query": query, "message": item["error"]})
                continue
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                collected.append(item)

    return collected, diagnostics


class ResearchResults(list):
    """List-compatible research output carrying provider diagnostics."""
    def __init__(self, items: list[dict[str, Any]], diagnostics: dict[str, Any]):
        super().__init__(items)
        self.diagnostics = diagnostics


def collect(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Return list-compatible records and retain source diagnostics."""
    items, diagnostics = collect_with_diagnostics(config)
    return ResearchResults(items, diagnostics)
