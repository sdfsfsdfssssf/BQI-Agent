from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.validate_source_evidence import validate_source_evidence


ALLOWED_FEED_HOSTS = {"raw.githubusercontent.com", "gist.githubusercontent.com", "gitlab.com"}
MAX_FEED_BYTES = 2_000_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_feed(url: str, *, timeout: int = 20) -> object:
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError as exc:
        raise ValueError("URL feed không hợp lệ.") from exc
    if (
        parts.scheme.lower() != "https"
        or host not in ALLOWED_FEED_HOSTS
        or parts.username is not None
        or parts.password is not None
        or port is not None
        or parts.fragment
    ):
        raise ValueError("Feed URL phải là HTTPS từ raw.githubusercontent.com, gist.githubusercontent.com hoặc gitlab.com; không redirect/cổng tùy chỉnh.")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "BQI-Agent/1.0 (+authorized source evidence feed)", "Accept": "application/json"},
    )
    opener = urllib.request.build_opener(_NoRedirect)
    with opener.open(request, timeout=timeout) as response:
        final = urlsplit(response.geturl())
        if (final.hostname or "").lower() != host or final.scheme.lower() != "https":
            raise ValueError("Feed redirect hoặc đổi host bị từ chối.")
        payload = response.read(MAX_FEED_BYTES + 1)
    if len(payload) > MAX_FEED_BYTES:
        raise ValueError("Feed vượt giới hạn 2 MB.")
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Feed không phải JSON UTF-8 hợp lệ.") from exc
    errors = validate_source_evidence(value)
    if errors:
        raise ValueError("Feed source evidence không hợp lệ: " + " | ".join(errors[:8]))
    return value


def main() -> int:
    url = os.environ.get("BQI_SOURCE_EVIDENCE_FEED_URL", "").strip()
    if not url:
        print("Authorized source feed chưa cấu hình; sẽ dùng BQI_SOURCE_EVIDENCE_JSON nếu có.")
        return 0
    output = Path(os.environ.get("BQI_SOURCE_EVIDENCE_PATH", "input/source_evidence.json"))
    try:
        value = fetch_feed(url)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output.parent,
                                         prefix=output.name + ".", suffix=".tmp", delete=False) as handle:
            temp = Path(handle.name)
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        temp.replace(output)
        count = len(value) if isinstance(value, list) else 1
        print(f"Authorized source feed refreshed: {count} evidence package(s).")
        return 0
    except Exception as exc:
        print(f"Authorized source feed unavailable; fallback will be attempted: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
