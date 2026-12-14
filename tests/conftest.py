import pytest

from app import create_app
from app.extensions import db
from app.models import ROLE_LECTURER, ROLE_STUDENT, Classroom, Enrollment, User

TEST_HMAC_KEY = bytes(range(32))
PASSWORD = "Password@123"


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "QR_HMAC_KEY": TEST_HMAC_KEY,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
            "WTF_CSRF_ENABLED": False,
        }
    )
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def data(app):
    """2 giảng viên, 3 sinh viên; gv1 có lớp ATTT01 gồm sv1, sv2."""
    with app.app_context():
        def make(username, role, code=None):
            u = User(username=username, full_name=username.upper(), role=role, student_code=code)
            u.set_password(PASSWORD)
            db.session.add(u)
            return u

        gv1, gv2 = make("gv1", ROLE_LECTURER), make("gv2", ROLE_LECTURER)
        sv1, sv2, sv3 = (make(f"sv{i}", ROLE_STUDENT, f"SV00{i}") for i in (1, 2, 3))
        db.session.flush()
        c1 = Classroom(code="ATTT01", name="An toàn thông tin", lecturer_id=gv1.id)
        c1.enrollments += [Enrollment(student=sv1), Enrollment(student=sv2)]
        db.session.add(c1)
        db.session.commit()
        return {"gv1": gv1.id, "gv2": gv2.id, "sv1": sv1.id, "sv2": sv2.id, "sv3": sv3.id, "c1": c1.id}


def login(client, username, password=PASSWORD, next_url=None):
    url = "/login" + (f"?next={next_url}" if next_url else "")
    return client.post(url, data={"username": username, "password": password})


# ---------------------------------------------------------------- B4/B5

FROZEN_START = 1_765_700_000.0  # chia hết cho 20 -> ranh giới cửa sổ QR dễ tính


@pytest.fixture
def frozen(monkeypatch):
    """Cố định đồng hồ của ứng dụng; test thay đổi frozen['t'] để 'tua' thời gian."""
    from app import clock

    state = {"t": FROZEN_START}
    monkeypatch.setattr(clock, "now_ts", lambda: state["t"])
    return state


def make_session(app, class_id, lecturer_id, minutes=15, rotate=20, title="Buổi 1"):
    from datetime import timedelta

    from app import clock
    from app.models import AttendanceSession

    with app.app_context():
        now = clock.utcnow()
        s = AttendanceSession(class_id=class_id, title=title, starts_at=now,
                              expires_at=now + timedelta(minutes=minutes),
                              rotate_seconds=rotate, created_by=lecturer_id)
        db.session.add(s)
        db.session.commit()
        return s.id


def make_token(session_id, class_id, now, rotate=20, key=TEST_HMAC_KEY):
    from app.crypto.qr_token import issue_qr_token

    return issue_qr_token(key, session_id, class_id, rotate, 5, now=now)[0]
