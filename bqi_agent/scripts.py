from __future__ import annotations

import hashlib
import re
from typing import Any


def _fingerprint(value: str) -> str:
    """Return a stable SHA-256 fingerprint for deduplication and traceability."""
    normalized = re.sub(r"\s+", " ", str(value)).strip().casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _clean_title(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().rstrip(" .!?。！？")


def _short_title(value: str, max_chars: int = 58) -> str:
    value = _clean_title(value)
    return value if len(value) <= max_chars else value[: max_chars - 1].rstrip() + "…"


def _safe_comedy_angle(source_title: str) -> str:
    """Use broad themes only; never put a real person's name/headline into fictional dialogue."""
    source = source_title.casefold()
    if any(word in source for word in ("phim", "diễn viên", "đạo diễn", "series")):
        return "một bộ phim đang được bàn luận"
    if any(word in source for word in ("tình yêu", "hẹn hò", "crush", "chia tay")):
        return "một tình huống tình cảm dở khóc dở cười"
    if any(word in source for word in ("thử thách", "trào lưu", "trend")):
        return "một thử thách vui nhộn"
    if any(word in source for word in ("hài", "cười", "tấu hài")):
        return "một tình huống hài hước"
    return "một chủ đề giải trí đang được quan tâm"


def make_scripts(idea: dict[str, Any]) -> dict[str, Any]:
    """Create a fictional Vietnamese comedy draft without attributing invented actions to real people."""
    topic_value = idea.get("trend_title") or idea.get("title") or idea.get("topic")
    if not topic_value:
        raise ValueError("Idea requires trend_title, title, or topic")
    source_topic = _clean_title(str(topic_value))
    topic = _safe_comedy_angle(source_topic)
    long_title = "Khi hội bạn định quay nhanh nhưng mọi thứ đi quá xa"
    short_title = "POV: Cả nhóm hiểu sai nhiệm vụ trong 30 giây"

    long_sections = [
        {
            "time": "00:00–00:25",
            "name": "Hook",
            "narration": (
                f"Có một điều rất lạ: đôi khi chỉ cần một ý tưởng nghe có vẻ đơn giản như “{topic}”, "
                "là đủ khiến một nhóm bạn bình thường biến thành một đội sản xuất hỗn loạn. "
                "Hôm nay, Nam chỉ muốn quay một video ngắn gọn trong mười phút. "
                "Nhưng cậu quên mất một quy tắc: khi có Vy và Bảo tham gia, không có chuyện gì chỉ mất mười phút cả."
            ),
            "visual": "Ba nhân vật hư cấu chuẩn bị quay video; cắt nhanh vào vẻ mặt tự tin của Nam.",
        },
        {
            "time": "00:25–01:00",
            "name": "Dẫn nhập",
            "narration": (
                "Nam nhận nhiệm vụ làm đạo diễn, Vy phụ trách nhắc lời thoại, còn Bảo được giao làm diễn viên chính. "
                "Nam viết lên bảng ba dòng: làm nhanh, làm gọn, và tuyệt đối không tự ý sáng tạo. "
                "Vy đọc xong liền hỏi: “Thế sáng tạo có bị trừ lương không?” Nam đáp: “Đây là dự án không lương, "
                "nên em cứ yên tâm là không có gì để trừ.” Bảo thì chẳng quan tâm. Cậu chỉ hỏi một câu: "
                "“Có đồ ăn sau khi quay không?” Nam gật đầu cho qua, dù trong túi chỉ còn đúng một chiếc bánh."
            ),
            "visual": "Bảng kế hoạch, ba nhân vật giới thiệu vai trò, chiếc bánh được giấu sau lưng.",
        },
        {
            "time": "01:00–01:45",
            "name": "Thử thách",
            "narration": (
                f"Cảnh đầu tiên phải giới thiệu chủ đề “{topic}” thật tự nhiên. Nam dặn Bảo bước vào khung hình, "
                "nhìn máy quay rồi nói một câu thật cuốn hút. Bảo gật đầu rất nghiêm túc. Máy quay bật. "
                "Bảo bước vào, nhìn thẳng ống kính và nói: “Xin chào, tôi đến đây để giải quyết vấn đề.” "
                "Nam hài lòng, cho đến khi nhận ra Bảo đang cầm một cây lau nhà như thể chuẩn bị đi đánh boss. "
                "Vy hỏi: “Sao lại có cây lau nhà?” Bảo trả lời: “Anh bảo phải tạo điểm nhấn. Em thấy nó nổi bật nhất phòng.” "
                "Nam hít một hơi thật sâu, quyết định bỏ qua và chuyển sang cảnh tiếp theo."
            ),
            "visual": "Cảnh quay thử đầu tiên, đạo cụ cây lau nhà xuất hiện như vật phẩm anh hùng.",
        },
        {
            "time": "01:45–02:30",
            "name": "Hiểu lầm",
            "narration": (
                "Nam đổi cách hướng dẫn: “Bảo, lần này em hãy diễn tự nhiên, cứ tưởng tượng mình đang nói chuyện với bạn thân.” "
                "Bảo lập tức quay sang Vy và kể hết chuyện mình nợ tiền trà sữa từ tháng trước. "
                "Vy không chịu thua, lấy điện thoại mở danh sách chuyển khoản rồi đọc từng khoản một. "
                "Nam vội vàng ra hiệu dừng, nhưng hai người đã tranh luận đến đoạn ai là người ăn miếng bánh cuối cùng. "
                "Máy quay vẫn chạy. Điều kỳ lạ là đoạn tranh cãi này lại có lượt xem thử cao nhất trong nhóm. "
                "Nam nhìn màn hình, bắt đầu nghi ngờ rằng có khi mình đang đạo diễn sai thể loại."
            ),
            "visual": "Hai nhân vật tranh luận hài hước; Nam đứng ngoài khung hình bất lực.",
        },
        {
            "time": "02:30–03:15",
            "name": "Cao trào",
            "narration": (
                "Để cứu buổi quay, Nam quyết định tự mình làm mẫu. Cậu đứng trước máy quay, chỉnh áo, vuốt tóc và nói: "
                "“Mọi thứ phải thật chuyên nghiệp.” Đúng lúc ấy, điện thoại phát âm báo hết pin, đèn quay tắt, "
                "còn chiếc bánh trong túi Nam rơi xuống sàn. Bảo nhanh tay nhặt lên, phủi nhẹ rồi hỏi: "
                "“Cái này có nằm trong kịch bản không?” Vy nhìn chiếc bánh, nhìn Nam rồi bình tĩnh nói: "
                "“Có lẽ đây mới là nhân vật chính.” Nam định phản đối, nhưng bụng cậu phát ra một tiếng rất rõ. "
                "Cả nhóm im lặng đúng hai giây rồi cùng bật cười."
            ),
            "visual": "Đèn quay tắt, bánh rơi chậm, ba nhân vật nhìn nhau rồi bật cười.",
        },
        {
            "time": "03:15–03:50",
            "name": "Payoff",
            "narration": (
                "Cuối cùng, Vy đề nghị giữ lại những khoảnh khắc hậu trường thay vì cố diễn thêm. "
                "Nam xem lại toàn bộ đoạn quay và phát hiện phần buồn cười nhất chính là những lần cả nhóm làm sai. "
                "Bảo lập tức nhận công: “Em đã nói rồi, em có năng khiếu tự nhiên.” Vy đáp: "
                "“Đúng, tự nhiên đến mức không ai kiểm soát được.” Nam quyết định đặt tên tập phim là "
                "“Kế hoạch mười phút và một buổi chiều biến mất”. Cả nhóm đồng ý, với điều kiện lần sau phải có đồ ăn thật."
            ),
            "visual": "Montage hậu trường và cảnh cả nhóm cùng xem lại video.",
        },
        {
            "time": "03:50–04:05",
            "name": "CTA",
            "narration": (
                "Nếu là Nam, bạn sẽ tiếp tục cố quay cho đúng kịch bản hay giữ lại những khoảnh khắc ngẫu nhiên này? "
                "Để lại lựa chọn của bạn và theo dõi CHUYỆN SAU 0 GIỜ để xem thử thách tiếp theo nhé."
            ),
            "visual": "End card kênh và câu hỏi dành cho người xem.",
        },
    ]

    short_beats = [
        {
            "time": "00:00–00:04", "name": "Hook",
            "dialogue": f"Nhóm mình định quay một video về “{topic}”. Nam bảo chỉ mất đúng mười phút thôi!",
            "visual": "Nam tự tin bấm đồng hồ đếm ngược.",
        },
        {
            "time": "00:04–00:13", "name": "Setup",
            "dialogue": "Bảo bước vào khung hình với cây lau nhà. Nam hỏi đạo cụ ở đâu ra. Bảo đáp: “Anh bảo phải tạo điểm nhấn mà!”",
            "visual": "Bảo tạo dáng như siêu anh hùng với cây lau nhà.",
        },
        {
            "time": "00:13–00:26", "name": "Escalation",
            "dialogue": "Vy bắt đầu nhắc lời thoại, nhưng Bảo lại kể chuyện nợ trà sữa. Nam càng giải thích, hai người càng tranh luận.",
            "visual": "Vy mở điện thoại, Nam cố ra hiệu dừng quay.",
        },
        {
            "time": "00:26–00:40", "name": "Punchline",
            "dialogue": "Nam thở dài: “Thôi, hỏng hết rồi!” Vy nhìn màn hình: “Không, đoạn này mới buồn cười nhất.” Bảo hỏi: “Vậy có được ăn bánh chưa?”",
            "visual": "Cả nhóm nhìn lại video rồi cùng bật cười.",
        },
        {
            "time": "00:40–00:48", "name": "CTA",
            "dialogue": "Bạn sẽ giữ đoạn hậu trường này hay quay lại từ đầu? Bình luận nhé!",
            "visual": "End card ngắn với câu hỏi.",
        },
    ]

    long_script = {
        "format": "long",
        "working_title": long_title,
        "target_duration": "khoảng 2–3 phút (theo tốc độ đọc giọng hiện tại)",
        "status": "draft_needs_editorial_review",
        "opening_hook": long_sections[0]["narration"],
        "sections": long_sections,
        "production_notes": [
            "Kịch bản hài hư cấu nguyên bản; Nam, Vy và Bảo là nhân vật tưởng tượng.",
            "Chỉ dùng xu hướng để chọn chủ đề chung; không gán lời nói hoặc hành động hư cấu cho người thật.",
            "Cần biên tập lời thoại, kiểm tra nhịp kể và thử đọc trước khi phát hành.",
            "Không biến tiêu đề RSS thành khẳng định sự thật; RSS chỉ là nguồn gợi ý chủ đề.",
        ],
    }
    short_script = {
        "format": "short",
        "working_title": short_title,
        "target_duration": "khoảng 25–35 giây (theo tốc độ đọc giọng hiện tại)",
        "status": "draft_needs_editorial_review",
        "beats": short_beats,
        "production_notes": [
            "Kịch bản hư cấu nguyên bản; nhân vật Nam, Vy và Bảo đều là nhân vật tưởng tượng; không sử dụng footage nguồn RSS.",
            "Cần kiểm tra khả năng đọc phụ đề trên màn hình điện thoại.",
        ],
    }
    combined = source_topic + "|" + long_script["working_title"] + "|" + short_script["working_title"]
    return {
        "topic": topic,
        "topic_fingerprint": _fingerprint(source_topic),
        "source_topic": source_topic,
        "source_evidence": idea.get("source_evidence"),
        "long_video": long_script,
        "short_video": short_script,
        "script_fingerprint": _fingerprint(combined),
    }
