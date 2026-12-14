"""B4: tạo phiên, sinh QR xoay vòng, đóng phiên."""
from urllib.parse import parse_qs, urlsplit

from app.crypto.qr_token import verify_qr_token
from app.extensions import db
from app.models import SESSION_CLOSED, AttendanceSession

from .conftest import FROZEN_START, TEST_HMAC_KEY, login, make_session


def token_from_url(url):
    return parse_qs(urlsplit(url).query)["t"][0]


def test_lecturer_creates_session(client, app, data, frozen):
    login(client, "gv1")
    resp = client.post(f"/lecturer/classes/{data['c1']}/sessions/new",
                       data={"title": "Buổi 5", "duration_minutes": "30", "rotate_seconds": "15"})
    assert resp.status_code == 302 and "/lecturer/sessions/" in resp.headers["Location"]
    with app.app_context():
        s = db.session.execute(db.select(AttendanceSession)).scalar_one()
        assert s.title == "Buổi 5" and s.rotate_seconds == 15 and s.status == "OPEN"
        assert (s.expires_at - s.starts_at).total_seconds() == 30 * 60
        assert len(s.id) == 36  # UUID


def test_invalid_session_input_rejected(client, app, data):
    login(client, "gv1")
    url = f"/lecturer/classes/{data['c1']}/sessions/new"
    for form in ({"title": "", "duration_minutes": "10"},
                 {"title": "x", "duration_minutes": "0"},
                 {"title": "x", "duration_minutes": "abc"},
                 {"title": "x", "duration_minutes": "10", "rotate_seconds": "1"},
                 {"title": "x", "duration_minutes": "10", "rotate_seconds": "9999"}):
        client.post(url, data=form)
    with app.app_context():
        assert db.session.execute(db.select(AttendanceSession)).first() is None


def test_qr_endpoint_returns_signed_rotating_token(client, app, data, frozen):
    sid = make_session(app, data["c1"], data["gv1"], rotate=20)
    login(client, "gv1")
    frozen["t"] = FROZEN_START + 7
    r1 = client.get(f"/lecturer/sessions/{sid}/qr").get_json()
    assert r1["active"] and r1["svg"].startswith("<svg") and r1["refresh_in"] == 13
    payload = verify_qr_token(TEST_HMAC_KEY, token_from_url(r1["url"]), 20, now=frozen["t"])
    assert payload["sid"] == sid and payload["cid"] == data["c1"]

    frozen["t"] += 20  # sang cửa sổ kế tiếp -> QR khác
    r2 = client.get(f"/lecturer/sessions/{sid}/qr").get_json()
    assert r2["window"] == r1["window"] + 1 and r2["url"] != r1["url"]


def test_qr_url_uses_public_base_url(client, app, data, frozen):
    app.config["PUBLIC_BASE_URL"] = "https://192.168.1.10:5050/"
    sid = make_session(app, data["c1"], data["gv1"])
    login(client, "gv1")
    url = client.get(f"/lecturer/sessions/{sid}/qr").get_json()["url"]
    assert url.startswith("https://192.168.1.10:5050/student/checkin?t=")


def test_no_qr_for_closed_or_expired_session(client, app, data, frozen):
    sid = make_session(app, data["c1"], data["gv1"], minutes=1)
    login(client, "gv1")
    frozen["t"] += 61
    assert client.get(f"/lecturer/sessions/{sid}/qr").status_code == 410

    sid2 = make_session(app, data["c1"], data["gv1"])
    client.post(f"/lecturer/sessions/{sid2}/close")
    assert client.get(f"/lecturer/sessions/{sid2}/qr").status_code == 410
    with app.app_context():
        s2 = db.session.get(AttendanceSession, sid2)
        assert s2.status == SESSION_CLOSED and s2.closed_at is not None


def test_session_access_control(client, app, data, frozen):
    sid = make_session(app, data["c1"], data["gv1"])
    login(client, "gv2")
    for path in ("", "/qr", "/live"):
        assert client.get(f"/lecturer/sessions/{sid}{path}").status_code == 404
    assert client.post(f"/lecturer/sessions/{sid}/close").status_code == 404
    assert client.post(f"/lecturer/classes/{data['c1']}/sessions/new",
                       data={"title": "x", "duration_minutes": "5"}).status_code == 404
    client.post("/logout")
    login(client, "sv1")
    assert client.get(f"/lecturer/sessions/{sid}/qr").status_code == 403


def test_live_and_detail_pages(client, app, data, frozen):
    sid = make_session(app, data["c1"], data["gv1"], minutes=10)
    login(client, "gv1")
    live = client.get(f"/lecturer/sessions/{sid}/live").get_json()
    assert live == {"state": "ACTIVE", "remaining_seconds": 600, "present": 0, "total": 2,
                    "rejected": 0, "records": []}
    html = client.get(f"/lecturer/sessions/{sid}").get_data(as_text=True)
    assert "Đang mở" in html and sid in html


def test_class_with_sessions_cannot_be_deleted(client, app, data, frozen):
    make_session(app, data["c1"], data["gv1"])
    login(client, "gv1")
    client.post(f"/lecturer/classes/{data['c1']}/delete")
    with app.app_context():
        from app.models import Classroom
        assert db.session.get(Classroom, data["c1"]) is not None
