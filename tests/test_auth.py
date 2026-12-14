import pytest

from app import create_app

from .conftest import login


def test_lecturer_login_redirects_to_lecturer_dashboard(client, data):
    resp = login(client, "gv1")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/lecturer/")


def test_student_login_redirects_to_student_dashboard(client, data):
    resp = login(client, "sv1")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/student/")


@pytest.mark.parametrize("username,password", [("sv1", "sai-mat-khau"), ("khong-ton-tai", "x")])
def test_bad_credentials_same_generic_error(client, data, username, password):
    resp = login(client, username, password)
    assert resp.status_code == 401
    assert "Sai tên đăng nhập hoặc mật khẩu" in resp.get_data(as_text=True)


def test_anonymous_redirected_to_login(client, data):
    resp = client.get("/lecturer/")
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_student_cannot_access_lecturer_pages(client, data):
    login(client, "sv1")
    assert client.get("/lecturer/").status_code == 403
    assert client.post("/lecturer/classes/new", data={"code": "X1", "name": "x"}).status_code == 403


def test_lecturer_cannot_access_student_pages(client, data):
    login(client, "gv1")
    assert client.get("/student/").status_code == 403


def test_next_redirect_internal_allowed(client, data):
    resp = login(client, "gv1", next_url="/lecturer/students")
    assert resp.headers["Location"].endswith("/lecturer/students")


@pytest.mark.parametrize("evil", ["https://evil.com", "//evil.com", "/\\evil.com", "javascript:alert(1)"])
def test_open_redirect_blocked(client, data, evil):
    resp = login(client, "gv1", next_url=evil)
    assert "evil" not in resp.headers["Location"] and "javascript" not in resp.headers["Location"]


def test_logout_requires_post_and_clears_session(client, data):
    login(client, "sv1")
    assert client.get("/logout").status_code == 405
    client.post("/logout")
    assert client.get("/student/").status_code == 302


def test_csrf_enforced_when_enabled(tmp_path):
    app = create_app({
        "TESTING": True, "SECRET_KEY": "x", "QR_HMAC_KEY": bytes(32),
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'c.db'}",
    })
    resp = app.test_client().post("/login", data={"username": "a", "password": "b"})
    assert resp.status_code == 400


def test_app_refuses_to_start_without_hmac_key(tmp_path):
    with pytest.raises(RuntimeError, match="QR_HMAC_KEY"):
        create_app({"SECRET_KEY": "x", "QR_HMAC_KEY": b"short",
                    "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'k.db'}"})
