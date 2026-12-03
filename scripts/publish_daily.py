from __future__ import annotations

import json
import os
from pathlib import Path

from bqi_agent.youtube_upload import upload_approved_plan_item


def publish_daily(output_dir="output", environ=None):
    env = os.environ if environ is None else environ
    folder = Path(output_dir)
    readiness_path = folder / "release-readiness.json"
    if not readiness_path.is_file():
        return {"status": "skipped", "reason": "Thiếu release-readiness.json."}
    readiness = json.loads(readiness_path.read_text(encoding="utf-8"))
    if readiness.get("publish_private_ready") is not True:
        return {"status": "skipped", "reason": "Release audit chưa cho phép upload."}
    plans = sorted(folder.glob("plan-*.json"))
    if not plans:
        return {"status": "skipped", "reason": "Không tìm thấy kế hoạch nội dung."}
    if not all(env.get(name) for name in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")):
        return {"status": "skipped", "reason": "Thiếu OAuth YouTube secrets."}
    privacy = "public" if readiness.get("publish_public_ready") is True and env.get("BQI_ALLOW_PUBLIC_UPLOAD") == "YES" else "private"
    results = []
    for fmt in ("long", "short"):
        manifest_path = folder / "production" / f"idea-01-{fmt}-manifest.json"
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            existing_id = manifest.get("youtube_video_id")
            status = manifest.get("publishing_status")
            if status == "uploaded" and existing_id:
                results.append({"format": fmt, "upload_status": "already_uploaded", "video_id": existing_id,
                                "url": manifest.get("youtube_url")})
                continue
            if status in {"uploading", "reconciliation_required", "unknown"}:
                results.append({"format": fmt, "upload_status": "reconciliation_required",
                                "reason": "Không tự thử lại để tránh đăng trùng; hãy đối chiếu YouTube Studio."})
                return {"status": "blocked", "privacy_status": privacy, "videos": results}
        video = folder / "production" / f"idea-01-{fmt}" / f"preview-{fmt}.mp4"
        result = upload_approved_plan_item(plans[-1], 1, fmt, video, privacy_status=privacy, environ=env)
        result["format"] = fmt
        results.append(result)
        (folder / "publishing-results.json").write_text(
            json.dumps({"status": "partial", "privacy_status": privacy, "videos": results},
                       ensure_ascii=False, indent=2), encoding="utf-8"
        )
    report = {"status": "uploaded", "privacy_status": privacy, "videos": results}
    (folder / "publishing-results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def main():
    result = publish_daily()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status") in {"uploaded", "skipped"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
