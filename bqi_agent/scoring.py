from __future__ import annotations

import re
from typing import Any

POSITIVE = {
    "hài", "hài hước", "phim ngắn", "giải trí", "viral", "trending",
    "bất ngờ", "cười", "tình huống", "hoạt hình", "show", "diễn viên",
    "web drama", "giới trẻ", "độc lạ", "thú vị",
}


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def score_item(item: dict[str, Any], config: dict[str, Any]) -> tuple[int, list[str], bool]:
    title = normalize(item.get("title", ""))
    score = 0
    reasons: list[str] = []
    for keyword in POSITIVE:
        if keyword in title:
            score += 1
            reasons.append(f"Khớp chủ đề: {keyword}")
    for keyword in config.get("allowed_topics", []):
        if normalize(keyword) in title:
            score += 2
            reasons.append(f"Đúng định hướng: {keyword}")
    excluded = [normalize(x) for x in config.get("excluded_topics", [])]
    blocked = [x for x in excluded if x and x in title]
    if blocked:
        return -100, [f"Loại trừ chủ đề: {', '.join(blocked)}"], False
    return score, reasons, score >= int(config.get("minimum_score", 2))


def rank_items(items: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    ranked = []
    for item in items:
        if item.get("error"):
            continue
        score, reasons, accepted = score_item(item, config)
        ranked.append({**item, "score": score, "reasons": reasons, "accepted": accepted})
    return sorted(ranked, key=lambda x: (x["accepted"], x["score"]), reverse=True)
