"""Kiểm thử đơn vị cho module ký/xác minh QR (HMAC-SHA256)."""
import hashlib
import hmac
import secrets

import pytest

from app.crypto.qr_token import (
    BadSignature,
    MalformedToken,
    TokenExpired,
    b64url_decode,
    b64url_encode,
    canonical_json,
    issue_qr_token,
    sign_payload,
    verify_qr_token,
    verify_signature,
)

KEY = bytes(range(32))
ROTATE = 20
NOW = 1_765_700_000.0  # mốc thời gian cố định -> test lặp lại được
SID = "5b0c8a3e-1111-4c2a-9d7e-0123456789ab"


def fresh_token(now=NOW, **kw):
    return issue_qr_token(KEY, SID, 7, ROTATE, now=now, **kw)


# ---------------------------------------------------------------- QR hợp lệ

def test_valid_token_roundtrip():
    token, payload = fresh_token()
    assert verify_qr_token(KEY, token, ROTATE, now=NOW) == payload
    assert payload["sid"] == SID and payload["cid"] == 7 and payload["v"] == 1


def test_signature_is_standard_hmac_sha256():
    """Đối chiếu với cách tính HMAC độc lập để chứng minh đúng chuẩn."""
    token, _ = fresh_token()
    body, sig = token.split(".")
    expected = hmac.new(KEY, body.encode(), hashlib.sha256).digest()
    assert b64url_decode(sig) == expected
    assert len(expected) == 32


def test_tokens_rotate_and_are_unique():
    t1, p1 = fresh_token(now=NOW)
    t2, p2 = fresh_token(now=NOW)
    t3, p3 = fresh_token(now=NOW + ROTATE)
    assert t1 != t2  # nonce khác nhau
    assert p1["w"] == p2["w"] and p3["w"] == p1["w"] + 1


def test_canonical_json_is_deterministic():
    assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1}) == b'{"a":2,"b":1}'


def test_previous_window_still_accepted_within_grace():
    """QR vừa đổi: QR của cửa sổ trước vẫn được chấp nhận trong khoảng dung sai."""
    token, payload = fresh_token(now=NOW)
    window_end = (payload["w"] + 1) * ROTATE
    verify_qr_token(KEY, token, ROTATE, now=window_end + 4)


# ---------------------------------------------------------------- QR bị sửa / giả mạo

@pytest.mark.parametrize(
    "field,value",
    [("sid", "phien-khac"), ("cid", 8), ("exp", 9_999_999_999), ("w", 0), ("v", 2)],
)
def test_tampered_payload_rejected(field, value):
    token, payload = fresh_token()
    _, sig = token.split(".")
    forged_body = b64url_encode(canonical_json(dict(payload, **{field: value})))
    with pytest.raises(BadSignature):
        verify_qr_token(KEY, f"{forged_body}.{sig}", ROTATE, now=NOW)


@pytest.mark.parametrize("byte_index", [0, 15, 31])
def test_flipped_signature_bit_rejected(byte_index):
    token, _ = fresh_token()
    body, sig = token.split(".")
    raw = bytearray(b64url_decode(sig))
    raw[byte_index] ^= 0x01
    with pytest.raises(BadSignature):
        verify_signature(KEY, f"{body}.{b64url_encode(bytes(raw))}")


def test_token_signed_with_other_key_rejected():
    _, payload = fresh_token()
    forged = sign_payload(secrets.token_bytes(32), payload)
    with pytest.raises(BadSignature):
        verify_qr_token(KEY, forged, ROTATE, now=NOW)


def test_truncated_signature_rejected():
    token, _ = fresh_token()
    body, sig = token.split(".")
    with pytest.raises(BadSignature):
        verify_signature(KEY, f"{body}.{sig[:20]}")


def test_signature_checked_before_payload_is_parsed():
    """Body rác + chữ ký sai phải báo BAD_SIGNATURE, chứng tỏ không parse dữ liệu chưa xác thực."""
    garbage_body = b64url_encode(b"{not json")
    with pytest.raises(BadSignature):
        verify_signature(KEY, f"{garbage_body}.{b64url_encode(b'x' * 32)}")


def test_validly_signed_but_wrong_schema_is_malformed():
    for payload in ([1, 2], {"v": 1, "sid": SID, "cid": True, "w": 1, "exp": 1, "n": "x"},
                    {"v": 1, "sid": "", "cid": 1, "w": 1, "exp": 1, "n": "x"}):
        with pytest.raises(MalformedToken):
            verify_signature(KEY, sign_payload(KEY, payload))


@pytest.mark.parametrize(
    "token",
    ["", "abc", "a.b.c", ".sig", "body.", "ab$c.def", "a b.cd", "x" * 2000, None, 123, b"a.b"],
)
def test_malformed_tokens_rejected(token):
    with pytest.raises(MalformedToken):
        verify_qr_token(KEY, token, ROTATE, now=NOW)


# ---------------------------------------------------------------- hết hạn

def test_expired_token_rejected():
    token, payload = fresh_token()
    with pytest.raises(TokenExpired):
        verify_qr_token(KEY, token, ROTATE, now=payload["exp"] + 1)


def test_old_rotated_token_rejected():
    token, _ = fresh_token(now=NOW)
    with pytest.raises(TokenExpired):
        verify_qr_token(KEY, token, ROTATE, now=NOW + 3 * ROTATE)


def test_future_window_rejected():
    token, _ = fresh_token(now=NOW + 5 * ROTATE)
    with pytest.raises(TokenExpired):
        verify_qr_token(KEY, token, ROTATE, now=NOW)


def test_error_codes():
    assert MalformedToken.code == "MALFORMED"
    assert BadSignature.code == "BAD_SIGNATURE"
    assert TokenExpired.code == "QR_EXPIRED"


def test_short_key_refused():
    with pytest.raises(ValueError):
        sign_payload(b"short-key", {"a": 1})
