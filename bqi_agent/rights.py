from __future__ import annotations

from datetime import datetime
from typing import Any


def asset_rights_review_passed(asset: dict[str, Any]) -> bool:
    review = asset.get("rights_review")
    if not isinstance(review, dict) or review.get("decision") != "approved":
        return False
    if not str(review.get("reviewed_by", "")).strip():
        return False
    reviewed_at = str(review.get("reviewed_at", "")).strip()
    try:
        parsed_reviewed_at = datetime.fromisoformat(reviewed_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if parsed_reviewed_at.tzinfo is None:
        return False
    if not str(review.get("rights_basis", "")).strip():
        return False
    required = ("likeness_release", "property_release", "trademark_review")
    return all(review.get(key) in {"cleared", "not_applicable"} for key in required)


def all_asset_rights_reviews_passed(assets: list[dict[str, Any]]) -> bool:
    return bool(assets) and all(asset_rights_review_passed(asset) for asset in assets)
