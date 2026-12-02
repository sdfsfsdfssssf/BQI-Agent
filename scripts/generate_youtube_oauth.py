from __future__ import annotations

import argparse
import os
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPE = ["https://www.googleapis.com/auth/youtube.upload"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tạo YouTube OAuth refresh token cục bộ; không tải token lên ChatGPT."
    )
    parser.add_argument("--client-secrets", default="client_secret.json")
    parser.add_argument("--output", default=".env.youtube")
    args = parser.parse_args()

    client_file = Path(args.client_secrets).expanduser()
    if not client_file.is_file():
        raise SystemExit(
            f"Không tìm thấy {client_file}. Tải OAuth Client JSON loại Desktop app từ Google Cloud Console."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), scopes=SCOPE)
    credentials = flow.run_local_server(host="localhost", port=0, access_type="offline", prompt="consent")
    if not credentials.refresh_token:
        raise SystemExit(
            "Google không trả refresh token. Thu hồi quyền ứng dụng cũ trong Google Account rồi chạy lại với prompt consent."
        )

    values = {
        "YOUTUBE_CLIENT_ID": credentials.client_id,
        "YOUTUBE_CLIENT_SECRET": credentials.client_secret,
        "YOUTUBE_REFRESH_TOKEN": credentials.refresh_token,
    }
    output = Path(args.output).expanduser()
    output.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="utf-8",
    )
    try:
        os.chmod(output, 0o600)
    except OSError:
        pass
    print(f"Đã lưu 3 giá trị OAuth vào {output.resolve()}")
    print("Không gửi file này trong chat và không commit lên GitHub.")
    print("Mở file cục bộ, thêm từng giá trị vào GitHub Settings > Secrets and variables > Actions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
