import io

from app.extensions import db
from app.models import Classroom, Enrollment, User

from .conftest import login


def test_create_class(client, app, data):
    login(client, "gv1")
    resp = client.post("/lecturer/classes/new", data={"code": "mmt01", "name": "Mạng máy tính"})
    assert resp.status_code == 302
    with app.app_context():
        c = db.session.execute(db.select(Classroom).filter_by(code="MMT01")).scalar_one()
        assert c.lecturer_id == data["gv1"]


def test_duplicate_or_invalid_class_code_rejected(client, data):
    login(client, "gv1")
    assert client.post("/lecturer/classes/new", data={"code": "ATTT01", "name": "x"}).status_code == 400
    assert client.post("/lecturer/classes/new", data={"code": "a b", "name": "x"}).status_code == 400


def test_other_lecturer_cannot_see_or_modify_class(client, data):
    login(client, "gv2")
    c1 = data["c1"]
    assert client.get(f"/lecturer/classes/{c1}").status_code == 404
    assert client.post(f"/lecturer/classes/{c1}/delete").status_code == 404
    assert client.post(f"/lecturer/classes/{c1}/students/add", data={"student_code": "SV003"}).status_code == 404


def test_add_and_remove_student(client, app, data):
    login(client, "gv1")
    c1 = data["c1"]
    client.post(f"/lecturer/classes/{c1}/students/add", data={"student_code": "sv003"})
    with app.app_context():
        assert db.session.get(Enrollment, (c1, data["sv3"])) is not None
    client.post(f"/lecturer/classes/{c1}/students/{data['sv3']}/remove")
    with app.app_context():
        assert db.session.get(Enrollment, (c1, data["sv3"])) is None


def test_add_unknown_student_shows_error(client, data):
    login(client, "gv1")
    resp = client.post(f"/lecturer/classes/{data['c1']}/students/add",
                       data={"student_code": "SV999"}, follow_redirects=True)
    assert "Không tìm thấy sinh viên" in resp.get_data(as_text=True)


def test_create_student_account(client, app, data):
    login(client, "gv1")
    resp = client.post("/lecturer/students/new", data={
        "username": "sv010", "full_name": "Nguyễn Mười", "student_code": "sv010", "password": "Abcdef@12"})
    assert resp.status_code == 302
    with app.app_context():
        u = db.session.execute(db.select(User).filter_by(username="sv010")).scalar_one()
        assert u.student_code == "SV010" and u.check_password("Abcdef@12")
        assert "Abcdef@12" not in u.password_hash  # mật khẩu được băm


def test_create_student_rejects_weak_password_and_duplicates(client, data):
    login(client, "gv1")
    base = {"username": "svx", "full_name": "X", "student_code": "SVX01"}
    assert client.post("/lecturer/students/new", data={**base, "password": "123"}).status_code == 400
    assert client.post("/lecturer/students/new",
                       data={**base, "student_code": "SV001", "password": "Abcdef@12"}).status_code == 400


def test_import_csv(client, app, data):
    login(client, "gv1")
    csv_text = (
        "student_code,full_name,password\n"
        "SV003,Sinh viên 3,\n"          # đã có tài khoản -> chỉ thêm vào lớp
        "SV001,Sinh viên 1,\n"          # đã có trong lớp
        "SV100,Sinh viên Mới,\n"        # tạo mới, sinh mật khẩu ngẫu nhiên
        "SV101,Có mật khẩu,Matkhau@1\n"  # tạo mới với mật khẩu cho trước
        ",Thiếu mã,\n"                  # lỗi
    )
    resp = client.post(
        f"/lecturer/classes/{data['c1']}/students/import",
        data={"file": (io.BytesIO(csv_text.encode("utf-8-sig")), "ds.csv")},
        content_type="multipart/form-data",
    )
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Thiếu student_code" in html
    # SV100 được sinh mật khẩu -> hiện trong bảng; SV101 tự có mật khẩu -> không hiện
    generated_table = html.split("Mật khẩu cấp mới", 1)[1]
    assert "SV100" in generated_table.split("</table>")[0]
    assert "SV101" not in generated_table.split("</table>")[0]
    with app.app_context():
        c1 = db.session.get(Classroom, data["c1"])
        codes = {s.student_code for s in c1.students}
        assert codes == {"SV001", "SV002", "SV003", "SV100", "SV101"}
        sv101 = db.session.execute(db.select(User).filter_by(student_code="SV101")).scalar_one()
        assert sv101.check_password("Matkhau@1")


def test_import_csv_missing_columns(client, data):
    login(client, "gv1")
    resp = client.post(
        f"/lecturer/classes/{data['c1']}/students/import",
        data={"file": (io.BytesIO(b"ma,ten\nSV1,A\n"), "x.csv")},
        content_type="multipart/form-data", follow_redirects=True,
    )
    assert "student_code" in resp.get_data(as_text=True)


def test_delete_empty_class(client, app, data):
    login(client, "gv1")
    client.post(f"/lecturer/classes/{data['c1']}/delete")
    with app.app_context():
        assert db.session.get(Classroom, data["c1"]) is None
        assert db.session.execute(db.select(Enrollment)).first() is None


def test_student_dashboard_lists_classes(client, data):
    login(client, "sv1")
    assert "ATTT01" in client.get("/student/").get_data(as_text=True)
    login_resp = client.post("/logout")
    assert login_resp.status_code == 302
    login(client, "sv3")
    assert "ATTT01" not in client.get("/student/").get_data(as_text=True)
