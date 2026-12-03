from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any


BILIBILI_SEARCH_ENDPOINT = "https://api.bilibili.com/x/web-interface/search/type"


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


def bilibili_search(query: str, limit: int = 15) -> list[dict[str, Any]]:
    """Discover Bilibili video metadata via its public search endpoint.

    Returned metadata is only a lead for human/source verification. It is not a
    transcript, proof of trend rank, permission to download, or reuse rights.
    """
    query = str(query).strip()
    if not query:
        return []
    params = urllib.parse.urlencode({
        "search_type": "video",
        "keyword": query[:80],
        "order": "click",
        "duration": 0,
        "page": 1,
        "page_size": max(1, min(int(limit), 20)),
    })
    request = urllib.request.Request(
        f"{BILIBILI_SEARCH_ENDPOINT}?{params}",
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; BQI-Agent/1.0; public metadata discovery)",
            "Referer": "https://www.bilibili.com/",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read(3_000_000).decode("utf-8"))
    except Exception as exc:
        return [{"error": f"Bilibili search failed: {type(exc).__name__}: {exc}", "query": query}]
    if not isinstance(payload, dict) or payload.get("code") != 0:
        return [{
            "error": f"Bilibili search returned an unexpected response (code={payload.get('code') if isinstance(payload, dict) else 'invalid'}).",
            "query": query,
        }]
    data = payload.get("data") or {}
    results = data.get("result") or []
    items: list[dict[str, Any]] = []
    for entry in results[:max(1, min(int(limit), 20))]:
        if not isinstance(entry, dict):
            continue
        bvid = str(entry.get("bvid") or "").strip()
        raw_url = str(entry.get("arcurl") or "").strip()
        url = raw_url if raw_url.startswith("https://www.bilibili.com/video/") else (
            f"https://www.bilibili.com/video/{bvid}" if bvid else ""
        )
        title = html.unescape(re.sub(r"<[^>]*>", "", str(entry.get("title") or ""))).strip()
        if not title or not url:
            continue
        items.append({
            "title": title,
            "url": url,
            "published": str(entry.get("pubdate") or ""),
            "source": f"Bilibili · {str(entry.get('author') or 'Unknown creator')}",
            "query": query,
            "language": "zh-CN",
            "region": "CN",
            "platform": "Bilibili",
            "platform_video_id": bvid,
            "views": int(entry.get("play") or 0),
            "duration": str(entry.get("duration") or ""),
            "discovery_type": "platform_search_metadata",
            "content_verified": False,
            "rights_verified": False,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        })
    return items


def collect(config: dict[str, Any]) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    seen: set[str] = set()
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
        for item in google_news_rss(
            query,
            int(config.get("max_items_per_feed", 15)),
            hl=str(feed.get("hl", "vi")),
            gl=str(feed.get("gl", "VN")),
            ceid=str(feed.get("ceid", "VN:vi")),
        ):
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                collected.append(item)

    # Bilibili is an additional platform-level discovery source. Its public search
    # endpoint is best-effort and may rate-limit; RSS research remains available.
    for query in config.get("bilibili_queries", []):
        for item in bilibili_search(str(query), int(config.get("max_items_per_platform_query", 10))):
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                collected.append(item)
    return collected
