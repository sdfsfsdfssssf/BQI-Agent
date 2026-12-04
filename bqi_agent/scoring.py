from __future__ import annotations

import re
from typing import Any

POSITIVE = {
    "hài", "hài hước", "phim ngắn", "giải trí", "viral", "trending",
    "bất ngờ", "cười", "tình huống", "hoạt hình", "show", "diễn viên",
    "web drama", "giới trẻ", "độc lạ", "thú vị",
    "搞笑", "短视频", "短剧", "喜剧", "娱乐", "热门", "爆笑", "挑战",
    "剧情", "反转", "生活", "综艺", "网红", "现代短剧", "都市短剧", "家庭短剧",\n    "职场短剧", "悬疑短剧", "甜宠短剧", "微短剧", "现实题材", "动画短片", "短剧全集",
}


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def _contains_keyword(title: str, keyword: str) -> bool:
    phrase = normalize(keyword)
    if not phrase:
        return False
    if " " in phrase:
        return phrase in title
    # Chinese does not use whitespace-delimited words; substring matching is intentional.
    if re.search(r"[\u4e00-\u9fff]", phrase):
        return phrase in title
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", title) is not None


def score_item(item: dict[str, Any], config: dict[str, Any]) -> tuple[int, list[str], bool]:
    title = normalize(item.get("title", ""))
    score = 0
    reasons: list[str] = []
    for keyword in POSITIVE:
        if _contains_keyword(title, keyword):
            score += 1
            reasons.append(f"Khớp chủ đề: {keyword}")
    for keyword in config.get("allowed_topics", []):
        if _contains_keyword(title, keyword):
            score += 2
            reasons.append(f"Đúng định hướng: {keyword}")
    excluded = [normalize(x) for x in config.get("excluded_topics", [])]
    blocked = [x for x in excluded if _contains_keyword(title, x)]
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
