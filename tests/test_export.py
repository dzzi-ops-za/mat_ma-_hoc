"""B6: kết quả điểm danh và xuất CSV / Excel."""
import csv
import io

from openpyxl import load_workbook

from app.extensions import db
from app.models import User
from app.services.export import safe_filename, sanitize_cell

from .conftest import login, make_session, make_token


def checkin(client, username, sess, class_id, now):
    login(client, username)
    assert client.post("/api/checkin", json={"token": make_token(sess, class_id, now)}).status_code == 201
    client.post("/logout")


def test_tc16_session_export_csv(client, app, data, frozen):
    sess = make_session(app, data["c1"], data["gv1"])
    checkin(client, "sv1", sess, data["c1"], frozen["t"])
    login(client, "gv1")
    resp = client.get(f"/lecturer/sessions/{sess}/export?fmt=csv")
    assert resp.status_code == 200 and resp.mimetype == "text/csv"
    assert 'filename="diem-danh_ATTT01_' in resp.headers["Content-Disposition"]
    assert resp.data.startswith(b"\xef\xbb\xbf")  # BOM để Excel đọc đúng tiếng Việt
    rows = list(csv.reader(io.StringIO(resp.data.decode("utf-8-sig"))))
    assert ["Có mặt / Sĩ số", "1/2"] in rows
    body = rows[rows.index(["STT", "MSSV", "Họ tên", "Trạng thái", "Giờ điểm danh", "IP"]) + 1:]
    assert [(r[1], r[3]) for r in body] == [("SV001", "Có mặt"), ("SV002", "Vắng")]
    assert body[0][5] == "127.0.0.1"


def test_tc16_session_export_xlsx(client, app, data, frozen):
    sess = make_session(app, data["c1"], data["gv1"])
    checkin(client, "sv2", sess, data["c1"], frozen["t"])
    login(client, "gv1")
    resp = client.get(f"/lecturer/sessions/{sess}/export?fmt=xlsx")
    assert resp.status_code == 200 and resp.headers["Content-Disposition"].endswith('.xlsx"')
    ws = load_workbook(io.BytesIO(resp.data)).active
    values = [[c for c in row] for row in ws.iter_rows(values_only=True)]
    assert values[0][0].startswith("Điểm danh ATTT01")
    statuses = {r[1]: r[3] for r in values if r and r[1] in ("SV001", "SV002")}
    assert statuses == {"SV001": "Vắng", "SV002": "Có mặt"}


def test_class_report_and_export(client, app, data, frozen):
    # sv1 có mặt cả 2 buổi, sv2 chỉ có mặt buổi 2
    s1 = make_session(app, data["c1"], data["gv1"], title="Buổi 1")
    checkin(client, "sv1", s1, data["c1"], frozen["t"])
    frozen["t"] += 3600
    s2 = make_session(app, data["c1"], data["gv1"], title="Buổi 2")
    checkin(client, "sv1", s2, data["c1"], frozen["t"])
    checkin(client, "sv2", s2, data["c1"], frozen["t"])

    login(client, "gv1")
    html = client.get(f"/lecturer/classes/{data['c1']}/report").get_data(as_text=True)
    assert "Tổng hợp điểm danh lớp ATTT01" in html
    rows = list(csv.reader(io.StringIO(
        client.get(f"/lecturer/classes/{data['c1']}/report/export?fmt=csv").data.decode("utf-8-sig"))))
    header_idx = next(i for i, r in enumerate(rows) if r and r[0] == "STT")
    assert rows[header_idx][-2:] == ["Số buổi có mặt", "Tỷ lệ (%)"]
    body = {r[1]: r for r in rows[header_idx + 1:]}
    assert body["SV001"][3:] == ["x", "x", "2", "100.0"]
    assert body["SV002"][3:] == ["", "x", "1", "50.0"]


def test_export_access_control(client, app, data, frozen):
    sess = make_session(app, data["c1"], data["gv1"])
    login(client, "gv2")
    assert client.get(f"/lecturer/sessions/{sess}/export?fmt=csv").status_code == 404
    assert client.get(f"/lecturer/classes/{data['c1']}/report/export").status_code == 404
    client.post("/logout")
    login(client, "sv1")
    assert client.get(f"/lecturer/sessions/{sess}/export").status_code == 403
    client.post("/logout")
    login(client, "gv1")
    assert client.get(f"/lecturer/sessions/{sess}/export?fmt=pdf").status_code == 400


def test_tc17_csv_formula_injection_neutralized(client, app, data, frozen):
    """Họ tên độc hại dạng công thức Excel phải được vô hiệu hóa khi xuất."""
    with app.app_context():
        u = db.session.get(User, data["sv1"])
        u.full_name = '=HYPERLINK("http://evil.example","bam vao")'
        db.session.commit()
    sess = make_session(app, data["c1"], data["gv1"])
    login(client, "gv1")
    text = client.get(f"/lecturer/sessions/{sess}/export?fmt=csv").data.decode("utf-8-sig")
    assert "'=HYPERLINK" in text
    ws = load_workbook(io.BytesIO(client.get(f"/lecturer/sessions/{sess}/export?fmt=xlsx").data)).active
    names = [row[2] for row in ws.iter_rows(values_only=True) if row and row[1] == "SV001"]
    assert names == ['\'=HYPERLINK("http://evil.example","bam vao")']


def test_absent_list_on_closed_session_page(client, app, data, frozen):
    sess = make_session(app, data["c1"], data["gv1"])
    checkin(client, "sv1", sess, data["c1"], frozen["t"])
    login(client, "gv1")
    client.post(f"/lecturer/sessions/{sess}/close")
    html = client.get(f"/lecturer/sessions/{sess}").get_data(as_text=True)
    assert "Danh sách lớp" in html and "Vắng: <strong" in html


def test_helpers():
    assert sanitize_cell("-1+2") == "'-1+2" and sanitize_cell("An") == "An" and sanitize_cell(5) == 5
    assert safe_filename("diem-danh", "ATTT01", "Đồ án") == "diem-danh_ATTT01_Do-an"
