"""B5: kịch bản kiểm thử điểm danh đầu-cuối (TCxx khớp với bảng kịch bản trong báo cáo)."""
import secrets

import pytest

from app import create_app
from app.crypto.qr_token import b64url_decode, b64url_encode, canonical_json, sign_payload
from app.extensions import db
from app.models import AttendanceRecord, CheckinAttempt

from .conftest import FROZEN_START, TEST_HMAC_KEY, login, make_session, make_token


@pytest.fixture
def sess(app, data, frozen):
    return make_session(app, data["c1"], data["gv1"], minutes=15, rotate=20)


def post_form(client, token):
    return client.post("/student/checkin", data={"token": token})


def post_api(client, token):
    return client.post("/api/checkin", json={"token": token})


def records(app, session_id=None):
    with app.app_context():
        stmt = db.select(AttendanceRecord)
        if session_id:
            stmt = stmt.filter_by(session_id=session_id)
        return db.session.execute(stmt).scalars().all()


def attempts(app):
    with app.app_context():
        return db.session.execute(db.select(CheckinAttempt).order_by(CheckinAttempt.id)).scalars().all()


# ---------------------------------------------------------------- TC01 QR hợp lệ

def test_tc01_valid_qr_form(client, app, data, frozen, sess):
    login(client, "sv1")
    resp = post_form(client, make_token(sess, data["c1"], frozen["t"]))
    assert resp.status_code == 201
    assert "Điểm danh thành công" in resp.get_data(as_text=True)
    [rec] = records(app)
    assert rec.student_id == data["sv1"] and rec.session_id == sess and rec.ip == "127.0.0.1"
    assert [(a.result, a.reason) for a in attempts(app)] == [("OK", "OK")]


def test_tc01_valid_qr_api_with_full_url(client, app, data, frozen, sess):
    login(client, "sv1")
    token = make_token(sess, data["c1"], frozen["t"])
    resp = post_api(client, f"https://lop.example/student/checkin?t={token}")
    assert resp.status_code == 201
    assert resp.get_json() == {"ok": True, "code": "OK", "message": "Điểm danh thành công.",
                               "session_title": "Buổi 1", "class_code": "ATTT01"}


def test_get_checkin_page_does_not_record(client, app, data, frozen, sess):
    login(client, "sv1")
    token = make_token(sess, data["c1"], frozen["t"])
    resp = client.get(f"/student/checkin?t={token}")
    assert resp.status_code == 200 and "Điểm danh" in resp.get_data(as_text=True)
    assert records(app) == []


# ---------------------------------------------------------------- TC02–TC05 QR bị sửa / giả mạo

def test_tc02_tampered_payload(client, app, data, frozen, sess):
    """Đổi sid sang phiên của lớp khác nhưng giữ chữ ký cũ."""
    other = make_session(app, data["c1"], data["gv1"], title="Phiên khác")
    token = make_token(sess, data["c1"], frozen["t"])
    body, sig = token.split(".")
    import json
    payload = json.loads(b64url_decode(body))
    forged = b64url_encode(canonical_json(dict(payload, sid=other))) + "." + sig
    login(client, "sv1")
    resp = post_api(client, forged)
    assert resp.status_code == 400 and resp.get_json()["code"] == "BAD_SIGNATURE"
    assert records(app) == []
    [att] = attempts(app)
    assert att.reason == "BAD_SIGNATURE" and att.session_id is None  # không tin sid chưa xác thực


def test_tc03_tampered_signature(client, app, data, frozen, sess):
    body, sig = make_token(sess, data["c1"], frozen["t"]).split(".")
    raw = bytearray(b64url_decode(sig))
    raw[-1] ^= 0x80
    login(client, "sv1")
    assert post_api(client, f"{body}.{b64url_encode(bytes(raw))}").get_json()["code"] == "BAD_SIGNATURE"


def test_tc04_forged_with_other_key(client, app, data, frozen, sess):
    login(client, "sv1")
    forged = make_token(sess, data["c1"], frozen["t"], key=secrets.token_bytes(32))
    assert post_api(client, forged).get_json()["code"] == "BAD_SIGNATURE"
    assert records(app) == []


@pytest.mark.parametrize("token", ["", "abc", "a.b.c", "!!!.???", None, 12345, ["x"]])
def test_tc05_malformed(client, app, data, frozen, sess, token):
    login(client, "sv1")
    resp = post_api(client, token)
    assert resp.status_code == 400 and resp.get_json()["code"] == "MALFORMED"


# ---------------------------------------------------------------- TC06–TC08 hết hạn / trạng thái

def test_tc06_qr_expired(client, app, data, frozen, sess):
    token = make_token(sess, data["c1"], frozen["t"])
    frozen["t"] += 60  # phiên vẫn mở, nhưng QR đã qua 3 cửa sổ
    login(client, "sv1")
    resp = post_api(client, token)
    assert resp.status_code == 410 and resp.get_json()["code"] == "QR_EXPIRED"


def test_tc06b_previous_window_qr_still_accepted(client, app, data, frozen, sess):
    """SV quét ngay trước khi QR đổi: vẫn hợp lệ trong khoảng dung sai."""
    token = make_token(sess, data["c1"], FROZEN_START + 19)
    frozen["t"] = FROZEN_START + 22
    login(client, "sv1")
    assert post_api(client, token).status_code == 201


def test_tc07_session_closed(client, app, data, frozen, sess):
    token = make_token(sess, data["c1"], frozen["t"])
    login(client, "gv1")
    client.post(f"/lecturer/sessions/{sess}/close")
    client.post("/logout")
    login(client, "sv1")
    resp = post_api(client, token)
    assert resp.status_code == 410 and resp.get_json()["code"] == "SESSION_CLOSED"


def test_tc08_session_expired_even_if_qr_fresh(client, app, data, frozen):
    sid = make_session(app, data["c1"], data["gv1"], minutes=1)
    token = make_token(sid, data["c1"], FROZEN_START + 58)  # QR hợp lệ tới +65
    frozen["t"] = FROZEN_START + 61                            # phiên hết hạn ở +60
    login(client, "sv1")
    resp = post_api(client, token)
    assert resp.status_code == 410 and resp.get_json()["code"] == "SESSION_EXPIRED"


def test_session_not_found(client, app, data, frozen, sess):
    """Chỉ xảy ra nếu khóa bị lộ; vẫn phải xử lý an toàn."""
    payload = {"v": 1, "sid": "khong-ton-tai", "cid": data["c1"], "w": int(frozen["t"] // 20),
               "exp": int(frozen["t"]) + 25, "n": "x"}
    login(client, "sv1")
    resp = post_api(client, sign_payload(TEST_HMAC_KEY, payload))
    assert resp.status_code == 404 and resp.get_json()["code"] == "SESSION_NOT_FOUND"


# ---------------------------------------------------------------- TC09–TC10 điểm danh lặp

def test_tc09_duplicate_same_and_new_qr(client, app, data, frozen, sess):
    login(client, "sv1")
    token = make_token(sess, data["c1"], frozen["t"])
    assert post_api(client, token).status_code == 201
    second = post_api(client, token)
    assert second.status_code == 409 and second.get_json()["code"] == "DUPLICATE"
    frozen["t"] += 40  # QR mới ở cửa sổ khác, cùng phiên
    third = post_api(client, make_token(sess, data["c1"], frozen["t"]))
    assert third.get_json()["code"] == "DUPLICATE"
    assert len(records(app, sess)) == 1
    assert [a.reason for a in attempts(app)] == ["OK", "DUPLICATE", "DUPLICATE"]


def test_tc10_race_condition_blocked_by_unique_constraint(client, app, data, frozen, sess, monkeypatch):
    """Giả lập 2 request đồng thời cùng vượt qua bước kiểm tra trùng trong mã."""
    import app.services.checkin as checkin

    monkeypatch.setattr(checkin, "already_checked_in", lambda *_: False)
    login(client, "sv1")
    token = make_token(sess, data["c1"], frozen["t"])
    assert post_api(client, token).status_code == 201
    resp = post_api(client, token)
    assert resp.status_code == 409 and resp.get_json()["code"] == "DUPLICATE"
    assert len(records(app, sess)) == 1


def test_same_student_can_attend_different_sessions(client, app, data, frozen, sess):
    sess2 = make_session(app, data["c1"], data["gv1"], title="Buổi 2")
    login(client, "sv1")
    assert post_api(client, make_token(sess, data["c1"], frozen["t"])).status_code == 201
    assert post_api(client, make_token(sess2, data["c1"], frozen["t"])).status_code == 201


# ---------------------------------------------------------------- TC11–TC13 quyền

def test_tc11_not_enrolled(client, app, data, frozen, sess):
    login(client, "sv3")
    resp = post_api(client, make_token(sess, data["c1"], frozen["t"]))
    assert resp.status_code == 403 and resp.get_json()["code"] == "NOT_ENROLLED"


def test_tc12_not_logged_in(client, app, data, frozen, sess):
    token = make_token(sess, data["c1"], frozen["t"])
    assert post_api(client, token).status_code == 401
    resp = client.get(f"/student/checkin?t={token}")
    assert resp.status_code == 302 and "/login?next=" in resp.headers["Location"]
    assert records(app) == []


def test_tc12b_qr_link_survives_login_redirect(client, app, data, frozen, sess):
    token = make_token(sess, data["c1"], frozen["t"])
    next_url = client.get(f"/student/checkin?t={token}").headers["Location"].split("next=")[1]
    from urllib.parse import unquote
    resp = login(client, "sv1", next_url=unquote(next_url).replace("&", "%26"))
    assert resp.headers["Location"].endswith(f"/student/checkin?t={token}")


def test_tc13_lecturer_cannot_check_in(client, app, data, frozen, sess):
    login(client, "gv1")
    assert post_api(client, make_token(sess, data["c1"], frozen["t"])).status_code == 403
    assert post_form(client, make_token(sess, data["c1"], frozen["t"])).status_code == 403


def test_api_requires_csrf_when_enabled(tmp_path, monkeypatch):
    app = create_app({"TESTING": True, "SECRET_KEY": "x", "QR_HMAC_KEY": TEST_HMAC_KEY,
                      "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'csrf.db'}"})
    resp = app.test_client().post("/api/checkin", json={"token": "a.b"})
    assert resp.status_code == 400  # thiếu X-CSRFToken


# ---------------------------------------------------------------- TC15 hạn chế: chuyển tiếp QR

def test_tc15_forwarded_qr_is_accepted_but_logged(client, app, data, frozen, sess):
    """HMAC KHÔNG ngăn được SV2 dùng QR hợp lệ SV1 gửi trong lúc còn hạn.
    Giảm thiểu: QR xoay 20 giây + IP/thiết bị được ghi lại để giảng viên đối chiếu."""
    token = make_token(sess, data["c1"], frozen["t"])
    login(client, "sv1")
    assert post_api(client, token).status_code == 201
    client.post("/logout")
    login(client, "sv2")
    resp = client.post("/api/checkin", json={"token": token},
                       environ_base={"REMOTE_ADDR": "10.9.8.7"}, headers={"User-Agent": "Phone-B"})
    assert resp.status_code == 201
    ips = {r.ip for r in records(app, sess)}
    assert ips == {"127.0.0.1", "10.9.8.7"}


def test_rejections_visible_to_lecturer(client, app, data, frozen, sess):
    login(client, "sv3")
    post_api(client, make_token(sess, data["c1"], frozen["t"]))
    client.post("/logout")
    login(client, "gv1")
    live = client.get(f"/lecturer/sessions/{sess}/live").get_json()
    assert live["rejected"] == 1
    assert "NOT_ENROLLED" in client.get(f"/lecturer/sessions/{sess}").get_data(as_text=True)


def test_student_history(client, app, data, frozen, sess):
    login(client, "sv1")
    post_api(client, make_token(sess, data["c1"], frozen["t"]))
    html = client.get("/student/").get_data(as_text=True)
    assert "Buổi 1" in html and "ATTT01" in html
