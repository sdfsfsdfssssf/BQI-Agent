from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

DOUYIN_SEARCH_URL = "https://www.douyin.com/search/"
SEARCH_TIMEOUT_SECONDS = 8


def _is_official_douyin_host(host: str) -> bool:
    normalized = str(host or "").strip().lower().rstrip(".")
    return normalized == "douyin.com" or normalized.endswith(".douyin.com")


def _extract_video_id(parsed: urllib.parse.SplitResult) -> str:
    match = re.search(r"/video/([0-9]{8,30})(?:/|$)", parsed.path)
    if match:
        return match.group(1)
    modal_ids = urllib.parse.parse_qs(parsed.query).get("modal_id", [])
    return modal_ids[0] if modal_ids and re.fullmatch(r"[0-9]{8,30}", modal_ids[0]) else ""


def _parse_douyin_index_payload(payload: str, query: str, limit: int, base_url: str) -> list[dict[str, Any]]:
    """Parse a public search result page and keep exact Douyin video URLs only."""
    lowered = payload.lower()
    if any(marker in lowered for marker in (
        "anomaly-modal", "captcha", "unusual traffic", "verify you are human",
        "our systems have detected unusual traffic", "recaptcha",
    )):
        return [{"error": "Public search index presented an anti-bot challenge; no bypass attempted.", "query": query}]

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    anchors = re.findall(
        r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>",
        payload, flags=re.I | re.S,
    )
    candidates = [href for href, _title in anchors]
    candidates.extend(re.findall(
        r"https?://[^\s\"'<>]*douyin\.com/video/[0-9]{8,30}[^\s\"'<>]*",
        html.unescape(payload), flags=re.I,
    ))
    for href in candidates:
        original_href = html.unescape(href.strip())
        absolute_href = urllib.parse.urljoin(base_url, original_href)
        try:
            parsed_href = urllib.parse.urlsplit(absolute_href)
            params = urllib.parse.parse_qs(parsed_href.query)
            target = next((params[key][0] for key in ("uddg", "q", "url") if params.get(key)), absolute_href)
            target = urllib.parse.unquote(target)
            parsed = urllib.parse.urlsplit(target)
            host = (parsed.hostname or "").lower()
            video_id = _extract_video_id(parsed)
            if (parsed.scheme.lower() != "https" or not _is_official_douyin_host(host)
                    or parsed.username is not None or parsed.password is not None
                    or parsed.port is not None or not video_id):
                continue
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


def _douyin_bing_rss_fallback(query: str, limit: int) -> list[dict[str, Any]]:
    """Read Bing's public RSS search results and retain only direct Douyin posts."""
    search_url = "https://www.bing.com/search?" + urllib.parse.urlencode({
        "format": "rss",
        "q": f"site:douyin.com/video {query[:80]}",
    })
    request = urllib.request.Request(search_url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; BQI-Agent/1.0; public RSS search)",
        "Accept": "application/rss+xml, application/xml, text/xml",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    try:
        with urllib.request.urlopen(request, timeout=SEARCH_TIMEOUT_SECONDS) as response:
            payload = response.read(5_000_000)
        root = ET.fromstring(payload)
    except urllib.error.HTTPError as exc:
        return [{"error": f"Bing RSS returned HTTP {exc.code}.", "query": query}]
    except Exception as exc:
        return [{"error": f"Bing RSS failed: {type(exc).__name__}: {exc}", "query": query}]

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in root.findall(".//item"):
        raw_url = html.unescape((item.findtext("link") or "").strip())
        title = html.unescape((item.findtext("title") or "").strip())
        try:
            parsed = urllib.parse.urlsplit(raw_url)
            host = (parsed.hostname or "").lower()
            video_id = _extract_video_id(parsed)
            if (parsed.scheme.lower() != "https" or not _is_official_douyin_host(host)
                    or parsed.username is not None or parsed.password is not None
                    or parsed.port is not None or not video_id):
                continue
            url = f"https://www.douyin.com/video/{video_id}"
            if url in seen:
                continue
            seen.add(url)
            results.append({
                "title": title or f"Douyin indexed result for {query} ({video_id})",
                "description": f"Bing RSS search result for {query}; content and rights remain unverified.",
                "url": url,
                "source": "Bing RSS index → Douyin",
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
        return [{"error": "Bing RSS returned no direct Douyin video URLs; other platforms are excluded.", "query": query}]
    return results



def _douyin_baidu_fallback(query: str, limit: int) -> list[dict[str, Any]]:
    """Search Baidu's public web index and retain only direct, official Douyin posts."""
    search_url = "https://www.baidu.com/s?" + urllib.parse.urlencode({
        "wd": f"site:douyin.com/video {query[:80]}",
        "rn": max(10, min(int(limit) * 2, 30)),
    })
    request = urllib.request.Request(search_url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    try:
        with urllib.request.urlopen(request, timeout=SEARCH_TIMEOUT_SECONDS) as response:
            payload = response.read(5_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return [{"error": f"Baidu search returned HTTP {exc.code}.", "query": query}]
    except Exception as exc:
        return [{"error": f"Baidu search failed: {type(exc).__name__}: {exc}", "query": query}]
    parsed = _parse_douyin_index_payload(payload, query, limit, "https://www.baidu.com/")
    if parsed and not parsed[0].get("error"):
        for item in parsed:
            item["source"] = "Baidu public search index → Douyin"
        return parsed
    return [{"error": f"Baidu search: {parsed[0].get('error', 'no direct Douyin result')}", "query": query}]


def _douyin_index_fallback(query: str, limit: int) -> list[dict[str, Any]]:
    """Try public search indexes; returned video URLs must still be Douyin."""
    providers = (
        (
            "DuckDuckGo",
            "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({
                "q": f"site:douyin.com/video {query[:80]}", "kl": "cn-zh",
            }),
            "https://html.duckduckgo.com/",
        ),
        (
            "Google",
            "https://www.google.com/search?" + urllib.parse.urlencode({
                "q": f"site:douyin.com/video {query[:80]}", "num": 20,
            }),
            "https://www.google.com/",
        ),
    )
    errors: list[str] = []
    for name, search_url, base_url in providers:
        request = urllib.request.Request(search_url, headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
        })
        try:
            with urllib.request.urlopen(request, timeout=SEARCH_TIMEOUT_SECONDS) as response:
                payload = response.read(5_000_000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            errors.append(f"{name} HTTP {exc.code}")
            continue
        except Exception as exc:
            errors.append(f"{name} {type(exc).__name__}: {exc}")
            continue
        parsed = _parse_douyin_index_payload(payload, query, limit, base_url)
        if parsed and not parsed[0].get("error"):
            return parsed
        errors.append(f"{name}: {parsed[0].get('error', 'no result')}")
    bing_results = _douyin_bing_rss_fallback(query, limit)
    if bing_results and not bing_results[0].get("error"):
        return bing_results
    errors.append(f"Bing RSS: {bing_results[0].get('error', 'no result')}")
    baidu_results = _douyin_baidu_fallback(query, limit)
    if baidu_results and not baidu_results[0].get("error"):
        return baidu_results
    errors.append(f"Baidu: {baidu_results[0].get('error', 'no result')}")
    return [{
        "error": "No public search index returned a Douyin video URL (" + "; ".join(errors) + "); no anti-bot or login bypass attempted.",
        "query": query,
    }]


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
        with urllib.request.urlopen(request, timeout=SEARCH_TIMEOUT_SECONDS) as response:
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
