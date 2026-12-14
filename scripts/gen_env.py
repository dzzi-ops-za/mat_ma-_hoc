"""Tạo file .env với SECRET_KEY và QR_HMAC_KEY ngẫu nhiên (dùng `secrets`, CSPRNG của hệ điều hành)."""
import secrets
import sys
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def main() -> int:
    if ENV_PATH.exists() and "--force" not in sys.argv:
        print(f"{ENV_PATH.name} đã tồn tại. Dùng --force để ghi đè (mọi QR cũ sẽ mất hiệu lực).")
        return 1
    ENV_PATH.write_text(
        f"SECRET_KEY={secrets.token_hex(32)}\n"
        f"QR_HMAC_KEY={secrets.token_hex(32)}\n"
        "QR_ROTATE_SECONDS=20\n"
        "QR_GRACE_SECONDS=5\n",
        encoding="utf-8",
    )
    ENV_PATH.chmod(0o600)
    print(f"Đã tạo {ENV_PATH.name} (quyền 600). Không commit file này lên Git.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
