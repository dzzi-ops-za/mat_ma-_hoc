"""Tạo dữ liệu mẫu để demo/kiểm thử thủ công.

Tài khoản mẫu (CHỈ dùng cho môi trường phát triển):
  Giảng viên : gv01 / Lecturer@123, gv02 / Lecturer@123
  Sinh viên  : sv001 … sv010 / Student@123

Chạy:  python -m scripts.seed           (bỏ qua bản ghi đã có)
       python -m scripts.seed --reset   (xóa toàn bộ CSDL rồi tạo lại)
"""
import sys

from app import create_app
from app.extensions import db
from app.models import ROLE_LECTURER, ROLE_STUDENT, Classroom, Enrollment, User

LECTURER_PASSWORD = "Lecturer@123"
STUDENT_PASSWORD = "Student@123"

LECTURERS = [("gv01", "Nguyễn Văn An"), ("gv02", "Trần Thị Bình")]
STUDENTS = [
    ("SV001", "Lê Minh Châu"), ("SV002", "Phạm Quốc Duy"), ("SV003", "Hoàng Thu Hà"),
    ("SV004", "Vũ Đức Huy"), ("SV005", "Đặng Ngọc Lan"), ("SV006", "Bùi Thanh Long"),
    ("SV007", "Đỗ Khánh Linh"), ("SV008", "Ngô Gia Minh"), ("SV009", "Dương Bảo Ngọc"),
    ("SV010", "Phan Tuấn Kiệt"),
]
CLASSES = [
    ("ATTT01", "An toàn thông tin – Nhóm 1", "gv01", STUDENTS[:6]),
    ("ATTT02", "An toàn thông tin – Nhóm 2", "gv01", STUDENTS[4:]),
    ("MMT01", "Mạng máy tính – Nhóm 1", "gv02", STUDENTS[::2]),
]


def get_or_create_user(username, full_name, role, password, student_code=None):
    user = db.session.execute(db.select(User).filter_by(username=username)).scalar_one_or_none()
    if user is None:
        user = User(username=username, full_name=full_name, role=role, student_code=student_code)
        user.set_password(password)
        db.session.add(user)
    return user


def main() -> None:
    app = create_app()
    with app.app_context():
        if "--reset" in sys.argv:
            db.drop_all()
            db.create_all()
            print("Đã xóa và tạo lại CSDL.")

        users = {u: get_or_create_user(u, n, ROLE_LECTURER, LECTURER_PASSWORD) for u, n in LECTURERS}
        for code, name in STUDENTS:
            users[code] = get_or_create_user(code.lower(), name, ROLE_STUDENT, STUDENT_PASSWORD, code)
        db.session.flush()

        for code, name, lecturer, members in CLASSES:
            classroom = db.session.execute(db.select(Classroom).filter_by(code=code)).scalar_one_or_none()
            if classroom is None:
                classroom = Classroom(code=code, name=name, lecturer_id=users[lecturer].id)
                db.session.add(classroom)
                db.session.flush()
            for student_code, _ in members:
                if not classroom.has_student(users[student_code].id):
                    classroom.enrollments.append(Enrollment(student=users[student_code]))

        db.session.commit()
        print("Seed xong: 2 giảng viên, 10 sinh viên, 3 lớp.")
        print(f"  gv01, gv02 / {LECTURER_PASSWORD}")
        print(f"  sv001 … sv010 / {STUDENT_PASSWORD}")


if __name__ == "__main__":
    main()
