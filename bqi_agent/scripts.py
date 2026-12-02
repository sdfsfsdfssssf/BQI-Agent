from __future__ import annotations

import hashlib
import re
from typing import Any


def _clean_title(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().rstrip(" .!?。！？")


def _short_title(value: str, max_chars: int = 58) -> str:
    value = _clean_title(value)
    return value if len(value) <= max_chars else value[: max_chars - 1].rstrip() + "…"


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.casefold().encode("utf-8")).hexdigest()[:16]


def make_scripts(idea: dict[str, Any]) -> dict[str, Any]:
    """Create original, editable first-draft structures without copying source media."""
    topic_value = idea.get("trend_title") or idea.get("title") or idea.get("topic")
    if not topic_value:
        raise ValueError("Idea requires trend_title, title, or topic")
    topic = _clean_title(str(topic_value))
    long_title = _short_title(f"Khi {topic}: Chuyện gì sẽ xảy ra?")
    short_title = _short_title(f"POV: {topic} và cái kết không ai ngờ", 90)

    long_script = {
        "format": "long",
        "working_title": long_title,
        "target_duration": "5–7 phút",
        "status": "draft_needs_editorial_review",
        "opening_hook": (
            f"Nếu một ngày bạn rơi vào tình huống liên quan đến “{topic}”, "
            "bạn sẽ xử lý thế nào?"
        ),
        "sections": [
            {
                "time": "00:00–00:25",
                "name": "Hook",
                "narration": "Đưa ra một câu hỏi hoặc tình huống bất ngờ; không khẳng định đây là sự kiện có thật.",
                "visual": "Cảnh diễn xuất hoặc hoạt họa tự sản xuất; tiêu đề lớn, dễ đọc.",
            },
            {
                "time": "00:25–01:15",
                "name": "Dẫn nhập",
                "narration": f"Giới thiệu chủ đề “{topic}” như điểm xuất phát cho một câu chuyện giải trí nguyên bản.",
                "visual": "Nhân vật, bối cảnh và đạo cụ do ê-kíp tự tạo hoặc có giấy phép.",
            },
            {
                "time": "01:15–04:30",
                "name": "Diễn biến",
                "narration": "Phát triển 3 tình huống tăng dần: hiểu lầm, lựa chọn khó xử, cú đảo chiều hài hước.",
                "visual": "Ba phân cảnh riêng; nhịp dựng thay đổi, không dùng lại clip không có quyền.",
            },
            {
                "time": "04:30–05:45",
                "name": "Payoff",
                "narration": "Giải quyết mâu thuẫn bằng một kết thúc bất ngờ nhưng hợp lý.",
                "visual": "Cảnh kết nguyên bản; giữ khoảng nghỉ ngắn trước punchline.",
            },
            {
                "time": "05:45–06:00",
                "name": "CTA",
                "narration": "Bạn sẽ chọn cách nào? Bình luận tình huống bạn muốn xem ở tập tiếp theo nhé.",
                "visual": "End card nhận diện kênh.",
            },
        ],
        "production_notes": [
            "Đây là dàn ý sáng tạo ban đầu, cần biên tập thành lời thoại tự nhiên trước khi thu âm.",
            "Không biến tiêu đề RSS thành khẳng định sự thật nếu chưa kiểm chứng độc lập.",
            "Không mô phỏng người thật hoặc sự kiện có thật theo cách gây hiểu nhầm.",
        ],
    }

    short_script = {
        "format": "short",
        "working_title": short_title,
        "target_duration": "35–50 giây",
        "status": "draft_needs_editorial_review",
        "beats": [
            {"time": "00:00–00:03", "name": "Hook", "dialogue": f"Bạn tưởng “{topic}” sẽ đơn giản ư?", "visual": "Cận cảnh biểu cảm bất ngờ."},
            {"time": "00:03–00:15", "name": "Setup", "dialogue": "Nhân vật tự tin nhận nhiệm vụ và lập tức gặp rắc rối đầu tiên.", "visual": "Một cảnh diễn xuất ngắn, nhịp nhanh."},
            {"time": "00:15–00:32", "name": "Escalation", "dialogue": "Mọi cách giải quyết đều khiến tình huống rối hơn.", "visual": "Hai lần cắt cảnh tăng nhịp."},
            {"time": "00:32–00:45", "name": "Punchline", "dialogue": "Hóa ra vấn đề nằm ở một chi tiết mà chẳng ai để ý!", "visual": "Reveal rõ ràng, phản ứng hài."},
            {"time": "00:45–00:50", "name": "CTA", "dialogue": "Bạn có đoán được cái kết không?", "visual": "Text CTA và nhận diện kênh."},
        ],
        "production_notes": [
            "Kịch bản hư cấu nguyên bản; không sử dụng footage nguồn RSS.",
            "Cần kiểm tra lời thoại, nhịp đọc và khả năng hiểu khi xem không bật tiếng.",
        ],
    }

    combined = long_script["working_title"] + "|" + short_script["working_title"]
    return {
        "topic": topic,
        "topic_fingerprint": _fingerprint(topic),
        "long_video": long_script,
        "short_video": short_script,
        "script_fingerprint": _fingerprint(combined),
    }
