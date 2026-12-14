from __future__ import annotations

import json
import os
from pathlib import Path

from bqi_agent.youtube_upload import upload_approved_plan_item
from bqi_agent.release_selection import select_release_candidate
from bqi_agent.upload_ledger import load_ledger, find_entry, record_entry, save_ledger, source_key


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
    try:
        plan_data = json.loads(plans[-1].read_text(encoding="utf-8"))
        ideas = plan_data.get("ideas") or []
        selected_idea = select_release_candidate(ideas)
        if selected_idea is None or int(selected_idea.get("rank", 0)) < 1:
            raise ValueError("Không có ý tưởng nguồn đã xác minh và được duyệt khớp hash.")
        rank = int(selected_idea["rank"])
        ledger_path = Path(env.get("BQI_UPLOAD_LEDGER_PATH", str(folder / "upload-ledger.json")))
        ledger = load_ledger(ledger_path)
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return {"status": "blocked", "reason": f"Không đọc được kế hoạch hoặc upload ledger: {exc}"}

    if not all(env.get(name) for name in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")):
        return {"status": "skipped", "reason": "Thiếu OAuth YouTube secrets."}
    privacy = "public" if readiness.get("publish_public_ready") is True and env.get("BQI_ALLOW_PUBLIC_UPLOAD") == "YES" else "private"
    results = []
    requested_format = str(env.get("BQI_PUBLISH_FORMAT", "both")).strip().lower()
    if requested_format not in {"long", "short", "both"}:
        return {"status": "blocked", "privacy_status": privacy, "videos": [],
                "reason": "BQI_PUBLISH_FORMAT phải là long, short hoặc both."}
    formats_to_publish = ("long", "short") if requested_format == "both" else (requested_format,)

    for fmt in formats_to_publish:
        manifest_path = folder / "production" / f"idea-{rank:02d}-{fmt}-manifest.json"
        manifest = {}
        if manifest_path.is_file():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                return {"status": "blocked", "privacy_status": privacy, "videos": results,
                        "reason": f"Manifest {fmt} không đọc được: {exc}"}

        source_metadata = manifest.get("source_video_metadata") or {}
        scripts = selected_idea.get("scripts") or {}
        evidence = scripts.get("source_evidence") or {}
        evidence_key = "long_video_source" if fmt == "long" else "short_video_source"
        format_evidence = evidence.get(evidence_key) if isinstance(evidence, dict) else {}
        if not isinstance(format_evidence, dict):
            format_evidence = {}
        format_source_url = str(
            source_metadata.get("source_url")
            or format_evidence.get("source_url")
            or selected_idea.get("source_url")
            or ""
        ).strip()
        format_idea = dict(selected_idea)
        format_idea["source_url"] = format_source_url
        key = source_key(format_idea, manifest)
        if not key:
            return {"status": "blocked", "privacy_status": privacy, "videos": results,
                    "reason": f"{fmt}: thiếu source key ổn định; chặn upload để tránh đăng trùng."}

        ledger_entry = find_entry(ledger, key, fmt)
        if ledger_entry:
            if ledger_entry.get("status") == "uploaded" and ledger_entry.get("video_id"):
                results.append({"format": fmt, "upload_status": "already_uploaded",
                                "video_id": ledger_entry["video_id"], "url": ledger_entry.get("url"),
                                "source_key": key})
                continue
            return {"status": "blocked", "privacy_status": privacy, "videos": results + [{
                "format": fmt, "upload_status": "reconciliation_required",
                "reason": "Ledger ghi nhận lần upload trước chưa xác định; cần đối chiếu YouTube Studio.",
                "source_key": key,
            }]}

        existing_id = manifest.get("youtube_video_id")
        status = manifest.get("publishing_status")
        if status == "uploaded" and existing_id:
            record_entry(ledger, key, fmt, "uploaded", existing_id, manifest.get("youtube_url"), format_source_url)
            save_ledger(ledger, ledger_path)
            results.append({"format": fmt, "upload_status": "already_uploaded",
                            "video_id": existing_id, "url": manifest.get("youtube_url"),
                            "source_key": key})
            continue
        if status in {"uploading", "reconciliation_required", "unknown"}:
            record_entry(ledger, key, fmt, "reconciliation_required", existing_id, manifest.get("youtube_url"), format_source_url)
            save_ledger(ledger, ledger_path)
            return {"status": "blocked", "privacy_status": privacy, "videos": results + [{
                "format": fmt, "upload_status": "reconciliation_required",
                "reason": "Manifest ghi nhận upload trước chưa xác định; hãy đối chiếu YouTube Studio.",
                "source_key": key,
            }]}

        # Persist intent before the network call. If the runner is interrupted,
        # the next run fails closed instead of silently uploading a duplicate.
        record_entry(ledger, key, fmt, "uploading", source_url=format_source_url)
        save_ledger(ledger, ledger_path)
        video = folder / "production" / f"idea-{rank:02d}-{fmt}" / f"preview-{fmt}.mp4"
        try:
            result = upload_approved_plan_item(plans[-1], rank, fmt, video,
                                               privacy_status=privacy, environ=env)
        except Exception as exc:
            record_entry(ledger, key, fmt, "reconciliation_required", source_url=format_source_url)
            save_ledger(ledger, ledger_path)
            return {"status": "blocked", "privacy_status": privacy, "videos": results + [{
                "format": fmt, "upload_status": "reconciliation_required",
                "reason": f"Upload gặp lỗi sau khi ghi intent; cần đối chiếu YouTube Studio: {type(exc).__name__}",
                "source_key": key,
            }]}

        result["format"] = fmt
        result["source_key"] = key
        if result.get("upload_status") != "uploaded" or not result.get("video_id"):
            record_entry(ledger, key, fmt, "reconciliation_required",
                         result.get("video_id"), result.get("url"), format_source_url)
            save_ledger(ledger, ledger_path)
            return {"status": "blocked", "privacy_status": privacy, "videos": results + [result],
                    "reason": "Không có video ID xác nhận; cần đối chiếu trước khi thử lại."}

        record_entry(ledger, key, fmt, "uploaded", result.get("video_id"), result.get("url"), format_source_url)
        save_ledger(ledger, ledger_path)
        results.append(result)
        (folder / "publishing-results.json").write_text(
            json.dumps({"status": "partial", "privacy_status": privacy, "videos": results},
                       ensure_ascii=False, indent=2), encoding="utf-8"
        )

    complete = all(item.get("upload_status") in {"uploaded", "already_uploaded"} for item in results)
    report = {"status": "uploaded" if complete else "partial", "privacy_status": privacy, "videos": results}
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
