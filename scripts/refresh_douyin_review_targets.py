from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit
import sys

# Running a file under scripts/ sets sys.path[0] to scripts/, not the repo root.
# Add the project root so the same entry point works in GitHub Actions and locally.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bqi_agent.douyin_discovery import douyin_public_search


def _official_host(host: str) -> bool:
    host = str(host or "").strip().lower().rstrip(".")
    return host == "douyin.com" or host.endswith(".douyin.com")


def _candidate(row: dict[str, Any], query: str) -> dict[str, Any] | None:
    if str(row.get("platform") or "").strip().casefold() != "douyin":
        return None
    raw_url = str(row.get("url") or "").strip()
    try:
        parsed = urlsplit(raw_url)
        if (parsed.scheme.lower() != "https" or not _official_host(parsed.hostname or "")
                or parsed.username is not None or parsed.password is not None
                or parsed.port is not None or parsed.fragment):
            return None
        import re
        path_match = re.search(r"/video/(\d{8,30})(?:/|$)", parsed.path)
        path_id = path_match.group(1) if path_match else ""
        modal_ids = parse_qs(parsed.query).get("modal_id", [])
        modal_id = modal_ids[0] if modal_ids else ""
        embedded_id = path_id or modal_id
        video_id = str(row.get("platform_video_id") or embedded_id).strip()
        if not re.fullmatch(r"\d{8,30}", video_id):
            return None
        if embedded_id and embedded_id != video_id:
            return None
    except ValueError:
        return None
    return {
        "title": str(row.get("title") or f"Douyin candidate {video_id}").strip(),
        "source_url": f"https://www.douyin.com/video/{video_id}",
        "source_video_id": video_id,
        "platform": "Douyin",
        "query": query,
        "discovery": str(row.get("source") or "public Douyin search") + "; search metadata only",
        "footage_type": "unknown",
        "content_verified": False,
        "rights_verified": False,
    }


def build_targets(
    config: dict[str, Any],
    seed: dict[str, Any],
    *,
    search_fn: Callable[[str, int], list[dict[str, Any]]] = douyin_public_search,
) -> dict[str, Any]:
    seed_candidates = seed.get("candidates", []) if isinstance(seed, dict) else []
    previous_ids = {
        str(item.get("source_video_id") or "").strip()
        for item in seed_candidates if isinstance(item, dict)
    }
    discovered: list[dict[str, Any]] = []
    seen: set[str] = set()
    errors: list[dict[str, str]] = []
    queries = [str(q).strip() for q in config.get("douyin_queries", []) if str(q).strip()]
    # Keep scheduled refresh bounded: one broad, high-signal query per run;
    # if the public indexes are blocked, immediately use the current Douyin-only seed.
    for query in queries[:1]:
        try:
            rows = search_fn(query, int(config.get("max_items_per_platform_query", 10)))
        except Exception as exc:
            errors.append({"query": query, "error": f"{type(exc).__name__}: {exc}"})
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            if row.get("error"):
                errors.append({"query": query, "error": str(row["error"])})
                continue
            candidate = _candidate(row, query)
            if candidate is None:
                continue
            video_id = candidate["source_video_id"]
            if video_id in seen or video_id in previous_ids:
                continue
            seen.add(video_id)
            discovered.append(candidate)
            if len(discovered) >= 2:
                break
        if len(discovered) >= 2:
            break

    if len(discovered) >= 2:
        chosen = discovered[:2]
        mode = "fresh_public_douyin_search"
    else:
        chosen = []
        for item in seed_candidates:
            if not isinstance(item, dict):
                continue
            candidate = _candidate({
                "platform": item.get("platform", "Douyin"),
                "url": item.get("source_url"),
                "platform_video_id": item.get("source_video_id"),
                "title": item.get("title"),
                "source": item.get("discovery", "curated seed"),
            }, str(item.get("query") or "seed fallback"))
            if candidate and candidate["source_video_id"] not in {x["source_video_id"] for x in chosen}:
                chosen.append(candidate)
            if len(chosen) >= 2:
                break
        mode = "seed_fallback_search_unavailable"

    if len(chosen) != 2:
        raise ValueError("Không tìm được hai URL Douyin khác nhau và seed fallback cũng không đủ hai nguồn.")

    for index, item in enumerate(chosen, start=1):
        item["slot"] = f"candidate_{'a' if index == 1 else 'b'}"

    return {
        "version": 1,
        "purpose": "internal_review_candidates_only",
        "discovered_at": datetime.now(timezone.utc).isoformat(),
        "platform": "Douyin",
        "discovery_mode": mode,
        "search_queries_attempted": len(queries),
        "fresh_candidates_found": len(discovered),
        "rights_verified": False,
        "content_verified": False,
        "production_use_approved": False,
        "search_errors": errors[:40],
        "note": "Public search metadata only. Internal review is not content verification or reuse permission.",
        "candidates": chosen,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh two Douyin candidate URLs for internal review only.")
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--seed", default="research/douyin_review_targets.json")
    parser.add_argument("--output", default="source-intake/douyin_review_targets.json")
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    seed = json.loads(Path(args.seed).read_text(encoding="utf-8"))
    result = build_targets(config, seed)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "discovery_mode": result["discovery_mode"],
        "fresh_candidates_found": result["fresh_candidates_found"],
        "search_queries_attempted": result["search_queries_attempted"],
        "selected_ids": [x["source_video_id"] for x in result["candidates"]],
        "search_errors": len(result["search_errors"]),
        "rights_verified": False,
        "production_use_approved": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
