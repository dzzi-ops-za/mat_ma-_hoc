"""Cấu hình ứng dụng. Mọi bí mật đọc từ biến môi trường (file .env), không ghi cứng trong mã."""
import os

from dotenv import load_dotenv

load_dotenv()

MIN_HMAC_KEY_BYTES = 32


def load_hmac_key(raw: str | None) -> bytes | None:
    """Đọc khóa HMAC dạng hex từ biến môi trường, kiểm tra độ dài tối thiểu 32 byte."""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        key = bytes.fromhex(raw)
    except ValueError as exc:
        raise RuntimeError("QR_HMAC_KEY phải là chuỗi hex.") from exc
    if len(key) < MIN_HMAC_KEY_BYTES:
        raise RuntimeError(
            f"QR_HMAC_KEY phải dài tối thiểu {MIN_HMAC_KEY_BYTES} byte "
            f"({MIN_HMAC_KEY_BYTES * 2} ký tự hex)."
        )
    return key


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    QR_HMAC_KEY = load_hmac_key(os.environ.get("QR_HMAC_KEY"))

    # Để trống thì create_app() dùng instance/attendance.db
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Thời gian mỗi QR còn hiệu lực trước khi xoay vòng (giây)
    QR_ROTATE_SECONDS = int(os.environ.get("QR_ROTATE_SECONDS", "20"))
    # Dung sai cho độ trễ mạng / lệch đồng hồ (giây)
    QR_GRACE_SECONDS = int(os.environ.get("QR_GRACE_SECONDS", "5"))

    # Giới hạn khi giảng viên tạo phiên
    SESSION_MAX_MINUTES = 300
    QR_ROTATE_MIN, QR_ROTATE_MAX = 10, 120

    # Địa chỉ điện thoại SV truy cập được, VD https://192.168.1.10:5050 (để trống = theo request)
    PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip()
    DISPLAY_TZ = os.environ.get("DISPLAY_TZ", "Asia/Ho_Chi_Minh")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_HTTPONLY = True

    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # giới hạn file upload (CSV) 1 MB
