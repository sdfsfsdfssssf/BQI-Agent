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


def _douyin_index_fallback(query: str, limit: int) -> list[dict[str, Any]]:
    """Find publicly indexed Douyin post URLs; never return links from other hosts."""
    search_url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({
        "q": f"site:douyin.com/video {query[:80]}",
        "kl": "cn-zh",
    })
    request = urllib.request.Request(search_url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; BQI-Agent/1.0; public search index)",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read(5_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return [{"error": f"Public search index returned HTTP {exc.code}; no access-control bypass attempted.", "query": query}]
    except Exception as exc:
        return [{"error": f"Public search index failed: {type(exc).__name__}: {exc}", "query": query}]
    if any(marker in payload.lower() for marker in ("anomaly-modal", "captcha", "unusual traffic", "verify you are human")):
        return [{"error": "Public search index presented an anti-bot challenge; no bypass attempted.", "query": query}]

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    anchors = re.findall(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", payload, flags=re.I | re.S)
    candidates = [href for href, _title in anchors]
    candidates.extend(re.findall(r"https?://[^\s\"'<>]*douyin\.com/video/[0-9]{8,30}[^\s\"'<>]*", html.unescape(payload), flags=re.I))
    for href in candidates:
        original_href = html.unescape(href.strip())
        href = original_href
        if href.startswith("//"):
            href = "https:" + href
        try:
            parsed_href = urllib.parse.urlsplit(href)
            params = urllib.parse.parse_qs(parsed_href.query)
            target = params.get("uddg", [href])[0]
            target = urllib.parse.unquote(target)
            parsed = urllib.parse.urlsplit(target)
            host = (parsed.hostname or "").lower()
            match = re.search(r"/video/([0-9]{8,30})(?:/|$)", parsed.path)
            if (parsed.scheme.lower() != "https" or host not in {"douyin.com", "www.douyin.com", "v.douyin.com"}
                    or parsed.username is not None or parsed.password is not None
                    or parsed.port is not None or not match):
                continue
            video_id = match.group(1)
            url = f"https://www.douyin.com/video/{video_id}"
            if url in seen:
                continue
            seen.add(url)
            title_match = next((title for candidate, title in anchors
                                if html.unescape(candidate.strip()) == original_href), "")
            title = html.unescape(re.sub(r"<[^>]+>", "", title_match)).strip()
            results.append({
                "title": title or f"Douyin indexed result for {query} ({video_id})",
                "description": f"Public search-index result for {query}; title and content remain unverified.",
                "url": url,
                "source": "Public search index → Douyin",
                "platform": "Douyin",
                "platform_video_id": video_id,
                "query": query,
                "language": "zh-CN",
                "region": "CN",
                "discovery_type": "douyin_public_search_index_metadata",
                "content_verified": False,
                "rights_verified": False,
                "collected_at": datetime.now(timezone.utc).isoformat(),
            })
            if len(results) >= limit:
                break
        except ValueError:
            continue
    if not results:
        return [{"error": "Public search index returned no valid Douyin video URLs; other platforms are excluded.", "query": query}]
    return results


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
        fallback = _douyin_index_fallback(query, safe_limit)
        if fallback and not fallback[0].get("error"):
            return fallback
        return [{"error": f"Douyin public search returned HTTP {exc.code}; index fallback: {fallback[0].get('error', 'no result')}", "query": query}]
    except Exception as exc:
        fallback = _douyin_index_fallback(query, safe_limit)
        if fallback and not fallback[0].get("error"):
            return fallback
        return [{"error": f"Douyin public search failed: {type(exc).__name__}: {exc}; index fallback: {fallback[0].get('error', 'no result')}", "query": query}]

    if "登录后" in payload or ("login" in payload[:300_000].lower() and "search" in payload[:300_000].lower()):
        fallback = _douyin_index_fallback(query, safe_limit)
        if fallback and not fallback[0].get("error"):
            return fallback
        return [{"error": f"Douyin public search page appears to require login; index fallback: {fallback[0].get('error', 'no result')}; no login bypass attempted.", "query": query}]
    # Public search results may embed JSON in HTML with one extra layer of
    # escaped quotes or slashes. Normalize serialization escapes only; never
    # decode signatures, cookies, or private API payloads.
    normalized_payload = html.unescape(payload).replace(r'\"', '"').replace(r'\/', '/')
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
        fallback = _douyin_index_fallback(query, safe_limit)
        if fallback and not fallback[0].get("error"):
            return fallback
        return [{"error": f"Douyin search page returned no parseable public video IDs; index fallback: {fallback[0].get('error', 'no result')}", "query": query}]

    results: list[dict[str, Any]] = []
    for video_id in ids[:safe_limit]:
        title = ""
        id_match = re.search(
            rf'"(?:aweme_id|awemeId)"\s*:\s*"?{re.escape(video_id)}"?',
            normalized_payload,
        )
        if id_match:
            # Douyin commonly places the post description beside its ID in
            # public search JSON. Treat it as an unverified title only.
            context = normalized_payload[max(0, id_match.start() - 2500):id_match.end() + 2500]
            desc_match = re.search(r'"desc"\s*:\s*"((?:\\.|[^"\\])*)"', context)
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
