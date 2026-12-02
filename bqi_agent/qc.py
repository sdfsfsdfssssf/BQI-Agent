from __future__ import annotations

from typing import Any


def check_script(script: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    if not script.get("working_title"):
        issues.append("Thiếu tiêu đề làm việc.")
    if script.get("format") == "long":
        sections = script.get("sections", [])
        if len(sections) < 4:
            issues.append("Video dài cần ít nhất 4 phần nội dung.")
        if not any(x.get("name") == "Hook" for x in sections):
            issues.append("Thiếu hook mở đầu.")
        if not any(x.get("name") == "Payoff" for x in sections):
            issues.append("Thiếu phần kết/payoff.")
    elif script.get("format") == "short":
        beats = script.get("beats", [])
        if len(beats) < 4:
            issues.append("Short cần ít nhất 4 nhịp nội dung.")
        if not any(x.get("name") == "Hook" for x in beats):
            issues.append("Thiếu hook 3 giây đầu.")
        if not any(x.get("name") == "Punchline" for x in beats):
            issues.append("Thiếu punchline/kết thúc.")
    else:
        issues.append("Định dạng kịch bản không hợp lệ.")

    # Prevent accidental publishing of unreviewed or unlicensed drafts.
    if script.get("status") != "approved":
        issues.append("Chưa được biên tập viên duyệt.")
    return issues


def quality_report(scripts: dict[str, Any]) -> dict[str, Any]:
    long_issues = check_script(scripts["long_video"])
    short_issues = check_script(scripts["short_video"])
    return {
        "passed_structure": not long_issues and not short_issues,
        "approved_for_production": False,
        "approved_for_publishing": False,
        "long_video_issues": long_issues,
        "short_video_issues": short_issues,
        "global_checks": [
            "Xác minh dữ kiện và ngữ cảnh nếu nội dung có yếu tố sự thật.",
            "Xác minh giấy phép của mọi hình ảnh, video, nhạc, font và hiệu ứng.",
            "Kiểm tra nội dung gây hiểu nhầm, quyền riêng tư và quyền hình ảnh.",
            "Kiểm tra phụ đề, âm thanh, thời lượng và tính nguyên bản.",
        ],
    }
