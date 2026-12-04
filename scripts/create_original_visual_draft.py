from __future__ import annotations

import asyncio
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

# When executed as "python scripts/...", Python places scripts/ rather than
# the repository root at sys.path[0]. Add the checkout root for package imports.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bqi_agent.production import script_to_srt
from bqi_agent.render import render_preview
from bqi_agent.visuals import create_visual_package


def story_plan() -> dict:
    # Original fiction written for BQI; no third-party script, footage, or images.
    long_text = [
        ("00:00–00:30","Tin nhắn lúc nửa đêm","Đúng mười hai giờ đêm, Nam nhận được tin nhắn lạ: Đừng mở chiếc hộp cơm trong tủ lạnh tầng bảy. Nam nhìn quanh văn phòng vắng tanh. Trên bàn, chiếc hộp inox vẫn nằm đó, bên ngoài ghi đúng tên cậu. Điều kỳ lạ là hôm nay Nam chưa từng mang cơm đi làm.","Nam nhìn chiếc hộp cơm bí ẩn."),
        ("00:30–01:00","Tiếng gõ bên trong","Vy, cô đồng nghiệp vẫn thường tăng ca, bước ra từ phòng họp. Vy nhìn chiếc hộp rồi tái mặt: Cậu cũng nhận được tin nhắn à? Cả hai cùng lùi lại. Từ trong hộp vang lên ba tiếng gõ rất khẽ. Nam nuốt nước bọt, còn Vy lấy cây thước dài nhất trên bàn.","Vy xuất hiện, cả hai nghe tiếng gõ."),
        ("01:00–01:30","Mở hộp","Họ quyết định mở nắp thật chậm. Không có quái vật, cũng chẳng có thứ gì đáng sợ. Bên trong là một chiếc bánh bao, tờ hóa đơn và mẩu giấy: Ai ăn chiếc bánh này phải trả lời một câu hỏi. Nam vừa thở phào thì điện thoại lại rung: Câu hỏi dành cho người mở hộp.","Hai người phát hiện bánh bao và mẩu giấy."),
        ("01:30–02:00","Câu hỏi khó","Màn hình hiện lên: Ai đã ăn chiếc bánh bao cuối cùng trong tủ lạnh công ty? Nam lập tức chỉ sang Vy. Vy chỉ ngược lại Nam. Cả hai tranh cãi như đang họp khẩn cấp. Đúng lúc ấy, camera an ninh xoay về phía họ. Một giọng nói vang lên: Hai đứa có biết đang đứng trước phòng của tôi không?","Nam và Vy đổ lỗi cho nhau."),
        ("02:00–02:30","Người thứ ba","Anh Bảo, trưởng nhóm, bước ra từ phòng máy chủ với chiếc áo khoác ngủ. Anh thừa nhận đã gửi tin nhắn để tìm người ăn vụng. Nhưng Bảo cũng không biết ai để chiếc hộp ở đây. Nam nhìn hóa đơn: ba chiếc bánh bao, thanh toán lúc mười một giờ năm mươi chín.","Bảo xuất hiện và thú nhận gửi tin."),
        ("02:30–03:00","Bằng chứng bất ngờ","Vy phóng to hóa đơn. Người mua là tài khoản giao hàng của chính Bảo. Bảo im lặng rồi thú nhận: Anh đặt đồ ăn khuya, buồn ngủ nên cất nhầm vào tủ lạnh tầng bảy. Còn chiếc bánh cuối cùng? Anh đã ăn từ lúc mười một giờ. Nam và Vy nhìn nhau.","Vy chỉ ra hóa đơn, Bảo ngượng ngùng."),
        ("03:00–03:30","Cú lật cuối","Nam đặt bánh xuống. Điện thoại lại rung: Cảm ơn đã tham gia. Phần thưởng của bạn là dọn tủ lạnh một tuần. Cả ba quay phắt lại. Trên màn hình máy tính hiện dòng chữ: Tin nhắn được gửi tự động bởi chính Nam, người đã lập lịch nhắc việc từ tuần trước rồi quên mất.","Tin nhắn tự động tiết lộ trò đùa."),
        ("03:30–04:00","Cái kết","Hóa ra Nam lên lịch trò đùa để nhắc cả nhóm dọn tủ lạnh, nhưng quên mất. Bảo phải trả tiền bánh, Vy được miễn trực nhật, còn Nam lau sạch mọi ngăn. Trước khi tắt đèn, Nam đặt mẩu giấy lên hộp: Đừng mở nếu chưa đọc nội quy. Nếu là Nam, bạn sẽ nhận lỗi hay giả vờ mất trí? Bình luận và đăng ký Chuyện Sau 0 Giờ nhé.","Cả nhóm dọn tủ lạnh và hỏi khán giả.")
    ]
    short_text = [
        ("00:00–00:07","Tin nhắn 0 giờ","Đúng nửa đêm, Nam nhận tin: Đừng mở hộp cơm trong tủ lạnh. Nhưng trên hộp lại ghi tên cậu!","Nam phát hiện hộp cơm bí ẩn."),
        ("00:07–00:14","Tiếng gõ","Vy vừa xuất hiện thì trong hộp vang lên ba tiếng gõ. Hai người lấy hết can đảm mở nắp.","Nam và Vy hoảng hốt mở hộp."),
        ("00:14–00:21","Bánh bao bí ẩn","Bên trong chỉ có một chiếc bánh bao và câu hỏi: Ai đã ăn chiếc cuối cùng?","Chiếc bánh bao và mẩu giấy."),
        ("00:21–00:28","Thủ phạm","Trưởng nhóm Bảo bước ra, thú nhận đã đặt đồ ăn rồi quên mất. Nhưng ai gửi tin nhắn?","Bảo xuất hiện với vẻ mặt ngái ngủ."),
        ("00:28–00:35","Cú twist","Điện thoại rung lên: Tin nhắn được lên lịch bởi chính Nam từ tuần trước!","Nam nhận ra mình tự tạo trò đùa."),
        ("00:35–00:42","Cái kết","Nam phải dọn tủ lạnh cả tuần. Bạn sẽ nhận lỗi hay giả vờ mất trí? Bình luận nhé!","Cả nhóm dọn tủ lạnh.")
    ]
    long_sections = [{"time":t,"name":n,"narration":v,"visual":img} for t,n,v,img in long_text]
    short_beats = [{"time":t,"name":n,"dialogue":v,"visual":img} for t,n,v,img in short_text]
    return {
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "channel":"BQI.P11","handle":"@BQI.P11","daily_targets":{"long_video":1,"short_video":1},
        "publishing_enabled":False,"source_evidence_count":0,
        "notice":"Kịch bản hư cấu nguyên bản; video minh họa không có giọng đọc. Cần thu âm trước khi xuất bản.",
        "ideas":[{
            "rank":1,"trend_title":"Chiếc hộp cơm lúc 0 giờ – hài tình huống nguyên bản",
            "source":"BQI original fiction","source_url":"",
            "production_mode":"original_illustrated_fallback",
            "source_evidence_supplied":False,"source_content_verified":False,
            "scripts":{
                "long_video":{"working_title":"Chiếc Hộp Cơm Lúc 0 Giờ: Cả Văn Phòng Bị Lừa","sections":long_sections},
                "short_video":{"working_title":"Tin Nhắn 0 Giờ Và Chiếc Hộp Cơm Bí Ẩn","beats":short_beats}
            }
        }]
    }


def main() -> int:
    output=Path("output")
    output.mkdir(parents=True,exist_ok=True)
    plan=story_plan()
    plan_path=output/"original-demo-plan.json"
    plan_path.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf-8")
    deliverables=[]
    for fmt in ("long","short"):
        script=plan["ideas"][0]["scripts"]["long_video" if fmt=="long" else "short_video"]
        subtitle=output/"production"/f"idea-01-{fmt}.srt"
        subtitle.parent.mkdir(parents=True,exist_ok=True)
        subtitle.write_text(script_to_srt(script),encoding="utf-8")
        images=create_visual_package(plan_path,1,fmt,output)
        thumbnail=output/f"thumbnail-{fmt}-draft.png"
        shutil.copy2(images[0],thumbnail)
        voice_text = " ".join(
            item.get("narration") or item.get("dialogue") or ""
            for item in (script.get("sections") or script.get("beats") or [])
        )
        voice_path=output/"production"/f"idea-01-{fmt}-voice.mp3"
        voice_status="not_generated"
        try:
            import edge_tts
            async def synthesize() -> None:
                communicate=edge_tts.Communicate(
                    voice_text,
                    voice="vi-VN-HoaiMyNeural",
                    rate="+3%",
                    volume="+0%"
                )
                await communicate.save(str(voice_path))
            asyncio.run(synthesize())
            if not voice_path.is_file() or voice_path.stat().st_size < 1024:
                raise RuntimeError("TTS returned an empty audio file")
            voice_status="generated_vi_VN_HoaiMyNeural"
            mp4=render_preview(plan_path,1,fmt,voice_path=voice_path)
        except Exception as exc:
            voice_status=f"unavailable: {type(exc).__name__}: {exc}"
            mp4=render_preview(plan_path,1,fmt)
        deliverables.append({
            "format":fmt,"mp4":str(mp4),"size_bytes":mp4.stat().st_size,
            "thumbnail":str(thumbnail),"subtitle":str(subtitle),
            "voice_audio":str(voice_path) if voice_path.is_file() else None,
            "audio_included":voice_path.is_file() and voice_status.startswith("generated"),
            "voice_status":voice_status,
            "status":"narrated_draft_not_publishable" if voice_status.startswith("generated") else "silent_visual_draft_not_publishable"
        })
    report={
        "status":"original_video_drafts_created",
        "reason":"Không có source evidence hợp lệ. Đây là minh họa nguyên bản, không phải footage phim Trung Quốc. Giọng đọc dùng TTS tiếng Việt miễn phí khi dịch vụ khả dụng.",
        "voice_recording_script":str(plan_path),"deliverables":deliverables,
        "public_upload":"blocked","publishing_note":"Bản nháp minh họa/TTS chưa được xác minh chất lượng cuối và không tự động đăng công khai."
    }
    (output/"original-demo-status.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
