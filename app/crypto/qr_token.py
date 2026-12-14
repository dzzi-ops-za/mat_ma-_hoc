"""Ký và xác minh token QR bằng HMAC-SHA256.

Chỉ dùng thư viện chuẩn đã được kiểm chứng (`hmac`, `hashlib`, `secrets`);
không tự cài đặt thuật toán mật mã.

Định dạng token:

    token   = B64URL(payload_json) "." B64URL(HMAC_SHA256(K, B64URL(payload_json)))
    payload = {"v":1, "sid":<uuid phiên>, "cid":<id lớp>, "w":<số cửa sổ>,
               "exp":<unix giây>, "n":<nonce>}

- HMAC được tính trên CHÍNH chuỗi base64 đã truyền đi, nên không phụ thuộc vào
  cách parse/serialize lại JSON ở phía máy chủ.
- `w = floor(now / rotate_seconds)`: QR tự đổi theo từng cửa sổ thời gian.
- `exp`: cuối cửa sổ + dung sai nhỏ cho độ trễ mạng.

Thứ tự xác minh (quan trọng): kiểm tra chữ ký TRƯỚC, chỉ khi chữ ký đúng mới
parse JSON và tin vào các trường bên trong.

Lưu ý: HMAC đảm bảo QR do máy chủ tạo và không bị sửa, nhưng KHÔNG ngăn được
việc một QR hợp lệ bị chuyển tiếp cho người khác trong thời gian còn hiệu lực.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any

TOKEN_VERSION = 1
MAX_TOKEN_LENGTH = 1024
SIGNATURE_BYTES = hashlib.sha256().digest_size  # 32
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class TokenError(Exception):
    """Lỗi xác minh token; `code` là mã lý do ngắn gọn dùng cho API và nhật ký."""

    code = "INVALID_TOKEN"

    def __init__(self, message: str = ""):
        super().__init__(message or self.code)


class MalformedToken(TokenError):
    code = "MALFORMED"


class BadSignature(TokenError):
    code = "BAD_SIGNATURE"


class TokenExpired(TokenError):
    code = "QR_EXPIRED"


# ---------------------------------------------------------------- tiện ích

def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    """Giải mã base64url không padding, từ chối mọi ký tự ngoài bảng chữ cái."""
    if not text or not _B64URL_RE.fullmatch(text) or len(text) % 4 == 1:
        raise MalformedToken("base64url không hợp lệ")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as exc:
        raise MalformedToken("base64url không hợp lệ") from exc


def canonical_json(payload: dict[str, Any]) -> bytes:
    """JSON chuẩn hóa: khóa sắp xếp, không khoảng trắng – cùng payload luôn cho cùng byte."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_window(now: float, rotate_seconds: int) -> int:
    if rotate_seconds <= 0:
        raise ValueError("rotate_seconds phải > 0")
    return int(now // rotate_seconds)


def _mac(key: bytes, message: bytes) -> bytes:
    return hmac.new(key, message, hashlib.sha256).digest()


def _check_key(key: bytes) -> None:
    if not isinstance(key, (bytes, bytearray)) or len(key) < 32:
        raise ValueError("Khóa HMAC phải là bytes dài tối thiểu 32 byte")


# ---------------------------------------------------------------- ký

def sign_payload(key: bytes, payload: dict[str, Any]) -> str:
    """Ký một payload tùy ý và trả về token `body.signature`."""
    _check_key(key)
    body = b64url_encode(canonical_json(payload))
    signature = _mac(key, body.encode("ascii"))
    return f"{body}.{b64url_encode(signature)}"


def issue_qr_token(
    key: bytes,
    session_id: str,
    class_id: int,
    rotate_seconds: int,
    grace_seconds: int = 5,
    now: float | None = None,
) -> tuple[str, dict[str, Any]]:
    """Sinh token cho cửa sổ thời gian hiện tại. Trả về (token, payload)."""
    now = time.time() if now is None else now
    window = compute_window(now, rotate_seconds)
    payload = {
        "v": TOKEN_VERSION,
        "sid": session_id,
        "cid": class_id,
        "w": window,
        "exp": (window + 1) * rotate_seconds + grace_seconds,
        "n": secrets.token_urlsafe(8),
    }
    return sign_payload(key, payload), payload


# ---------------------------------------------------------------- xác minh

def verify_signature(key: bytes, token: Any) -> dict[str, Any]:
    """Bước 1: kiểm tra cấu trúc + chữ ký HMAC; chỉ sau đó mới parse payload.

    Ném MalformedToken / BadSignature. Trả về payload đã kiểm tra kiểu dữ liệu.
    """
    _check_key(key)
    if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_LENGTH:
        raise MalformedToken("token rỗng, sai kiểu hoặc quá dài")
    parts = token.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise MalformedToken("token phải có dạng body.signature")
    body, sig_text = parts

    b64url_decode(body)  # chỉ kiểm tra phần body đúng bảng mã base64url
    signature = b64url_decode(sig_text)
    expected = _mac(key, body.encode("ascii"))

    # So sánh thời gian hằng: không lộ số byte khớp qua thời gian phản hồi.
    if not hmac.compare_digest(signature, expected):
        raise BadSignature("chữ ký HMAC không khớp – dữ liệu bị sửa hoặc giả mạo")

    # Chữ ký đúng => payload do máy chủ tạo; vẫn kiểm tra kiểu để phòng lỗi lập trình.
    try:
        payload = json.loads(b64url_decode(body).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MalformedToken("payload không phải JSON hợp lệ") from exc
    _validate_payload_schema(payload)
    return payload


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_payload_schema(payload: Any) -> None:
    if not isinstance(payload, dict):
        raise MalformedToken("payload phải là object")
    if payload.get("v") != TOKEN_VERSION:
        raise MalformedToken("phiên bản token không được hỗ trợ")
    if not isinstance(payload.get("sid"), str) or not payload["sid"]:
        raise MalformedToken("thiếu sid")
    for field in ("cid", "w", "exp"):
        if not _is_int(payload.get(field)):
            raise MalformedToken(f"trường {field} phải là số nguyên")
    if not isinstance(payload.get("n"), str):
        raise MalformedToken("thiếu nonce")


def check_freshness(
    payload: dict[str, Any],
    rotate_seconds: int,
    now: float | None = None,
    max_window_lag: int = 1,
) -> None:
    """Bước 2: QR phải còn hạn (`exp`) và thuộc cửa sổ hiện tại hoặc ngay trước đó."""
    now = time.time() if now is None else now
    if now > payload["exp"]:
        raise TokenExpired("QR đã hết hạn")
    current = compute_window(now, rotate_seconds)
    if payload["w"] > current:
        raise TokenExpired("QR thuộc cửa sổ thời gian tương lai")
    if payload["w"] < current - max_window_lag:
        raise TokenExpired("QR thuộc cửa sổ thời gian đã qua")


def verify_qr_token(
    key: bytes,
    token: Any,
    rotate_seconds: int,
    now: float | None = None,
    max_window_lag: int = 1,
) -> dict[str, Any]:
    """Xác minh đầy đủ phần mật mã + thời hạn của QR. Kiểm tra phiên/CSDL do tầng API làm."""
    payload = verify_signature(key, token)
    check_freshness(payload, rotate_seconds, now=now, max_window_lag=max_window_lag)
    return payload
