from __future__ import annotations

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any


def google_news_rss(query: str, limit: int = 15) -> list[dict[str, str]]:
    """Read public RSS metadata only; never downloads linked media."""
    params = urllib.parse.urlencode({"q": query, "hl": "vi", "gl": "VN", "ceid": "VN:vi"})
    url = f"https://news.google.com/rss/search?{params}"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "BQI-Agent/0.1 (+RSS metadata research)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read(2_000_000)
        root = ET.fromstring(payload)
    except Exception as exc:
        return [{"error": f"RSS fetch failed: {type(exc).__name__}: {exc}", "query": query}]

    items: list[dict[str, str]] = []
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
                "collected_at": datetime.now(timezone.utc).isoformat(),
            })
    return items


def collect(config: dict[str, Any]) -> list[dict[str, str]]:
    collected: list[dict[str, str]] = []
    seen: set[str] = set()
    for query in config.get("rss_queries", []):
        for item in google_news_rss(query, int(config.get("max_items_per_feed", 15))):
            url = item.get("url", "")
            if url and url not in seen:
                seen.add(url)
                collected.append(item)
    return collected
