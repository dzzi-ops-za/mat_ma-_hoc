"""Minh họa ký/xác minh token QR từ dòng lệnh (dùng để chụp minh chứng cho báo cáo).

Chạy: python -m scripts.demo_token
"""
import secrets
import time

from app.crypto.qr_token import (
    TokenError,
    b64url_decode,
    b64url_encode,
    canonical_json,
    issue_qr_token,
    sign_payload,
    verify_qr_token,
)

ROTATE = 20


def show(label, token, key, now=None):
    try:
        payload = verify_qr_token(key, token, ROTATE, now=now)
        print(f"[CHẤP NHẬN] {label}\n            payload={payload}")
    except TokenError as exc:
        print(f"[TỪ CHỐI ] {label}\n            {exc.code}: {exc}")


def main():
    key = secrets.token_bytes(32)
    now = time.time()
    token, payload = issue_qr_token(key, "3f6c-demo-session", 1, ROTATE, now=now)
    body, sig = token.split(".")
    print("Token:", token, "\n")

    show("1. QR hợp lệ", token, key, now)

    forged = dict(payload, sid="phien-khac")
    show("2. Sửa sid trong payload, giữ chữ ký cũ",
         b64url_encode(canonical_json(forged)) + "." + sig, key, now)

    raw_sig = bytearray(b64url_decode(sig))
    raw_sig[0] ^= 0x01
    show("3. Lật 1 bit của chữ ký", f"{body}.{b64url_encode(bytes(raw_sig))}", key, now)

    show("4. Kẻ tấn công tự ký bằng khóa khác",
         sign_payload(secrets.token_bytes(32), payload), key, now)

    show("5. Dùng lại QR sau khi hết hạn (now + 60s)", token, key, now + 60)

    show("6. Token sai định dạng", "khong-phai-token", key, now)


if __name__ == "__main__":
    main()
