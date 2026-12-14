from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

DOUYIN_SEARCH_URL = "https://www.douyin.com/search/"


def douyin_public_search(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Discover public Douyin video links from the public web search page.

    This uses no cookies, account session, proxy, signature forgery, or private API.
    If Douyin requires login or changes its page format, return a diagnostic error.
    Search metadata is never treated as proof of content or reuse rights.
    """
    query = str(query).strip()
    if not query:
        return []
    safe_limit = max(1, min(int(limit), 20))
    url = DOUYIN_SEARCH_URL + urllib.parse.quote(query[:80], safe="") + "?type=video"
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; BQI-Agent/1.0; public Douyin search)",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read(5_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return [{"error": f"Douyin public search returned HTTP {exc.code}; no access-control bypass attempted.", "query": query}]
    except Exception as exc:
        return [{"error": f"Douyin public search failed: {type(exc).__name__}: {exc}", "query": query}]

    if "登录后" in payload or ("login" in payload[:300_000].lower() and "search" in payload[:300_000].lower()):
        return [{"error": "Douyin public search page appears to require login; agent will not bypass the login wall.", "query": query}]
    # Public search results may embed JSON in HTML with one extra layer of
    # escaped quotes or slashes. Normalize serialization escapes only; never
    # decode signatures, cookies, or private API payloads.
    normalized_payload = html.unescape(payload).replace(r'\"', '"').replace(r'/', '/')
    patterns = (
        r'"(?:aweme_id|awemeId)"\s*:\s*"?([0-9]{8,30})"?',
        r'douyin\.com/video/([0-9]{8,30})',
    )
    ids: list[str] = []
    for pattern in patterns:
        for video_id in re.findall(pattern, normalized_payload):
            if video_id not in ids:
                ids.append(video_id)
        if ids:
            break
    if not ids:
        return [{"error": "Douyin search page returned no parseable public video IDs; page format may have changed or results may require login.", "query": query}]

    results: list[dict[str, Any]] = []
    for video_id in ids[:safe_limit]:
        title = ""
        id_match = re.search(
            rf'"(?:aweme_id|awemeId)"\\s*:\\s*"?{re.escape(video_id)}"?',
            normalized_payload,
        )
        if id_match:
            # Douyin commonly places the post description beside its ID in
            # public search JSON. Treat it as an unverified title only.
            context = normalized_payload[max(0, id_match.start() - 2500):id_match.end() + 2500]
            desc_match = re.search(r'"desc"\\s*:\\s*"((?:\\\\.|[^"\\\\])*)"', context)
            if desc_match:
                try:
                    title = json.loads('"' + desc_match.group(1) + '"').strip()
                except json.JSONDecodeError:
                    title = html.unescape(desc_match.group(1)).strip()
        results.append({
            "title": title or f"Douyin search result for {query} ({video_id})",
            "description": f"Search keyword: {query}. Public title metadata is not content verification or reuse permission.",
            "url": f"https://www.douyin.com/video/{video_id}",
            "source": "Douyin public web search",
            "platform": "Douyin",
            "platform_video_id": video_id,
            "query": query,
            "language": "zh-CN",
            "region": "CN",
            "discovery_type": "douyin_public_search_metadata",
            "content_verified": False,
            "rights_verified": False,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        })
    return results
