"""Nghiệp vụ quản lý lớp/sinh viên, tách khỏi route để dễ kiểm thử."""
import csv
import io
import re
import secrets
from dataclasses import dataclass, field

from ..extensions import db
from ..models import ROLE_STUDENT, Classroom, Enrollment, User

CLASS_CODE_RE = re.compile(r"^[A-Za-z0-9_.-]{2,32}$")
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,64}$")
STUDENT_CODE_RE = re.compile(r"^[A-Za-z0-9]{3,32}$")
MIN_PASSWORD_LEN = 8
MAX_IMPORT_ROWS = 1000


class ValidationError(ValueError):
    pass


def validate_class(code: str, name: str, exclude_id: int | None = None) -> tuple[str, str]:
    code, name = code.strip().upper(), name.strip()
    if not CLASS_CODE_RE.fullmatch(code):
        raise ValidationError("Mã lớp gồm 2–32 ký tự chữ, số, '.', '_' hoặc '-'.")
    if not 1 <= len(name) <= 200:
        raise ValidationError("Tên lớp không được trống và tối đa 200 ký tự.")
    existing = db.session.execute(db.select(Classroom).filter_by(code=code)).scalar_one_or_none()
    if existing is not None and existing.id != exclude_id:
        raise ValidationError(f"Mã lớp {code} đã tồn tại.")
    return code, name


def find_student_by_code(student_code: str) -> User | None:
    return db.session.execute(
        db.select(User).filter_by(student_code=student_code.strip().upper(), role=ROLE_STUDENT)
    ).scalar_one_or_none()


def create_student(username: str, full_name: str, student_code: str, password: str) -> User:
    """Tạo tài khoản sinh viên (chưa commit). Ném ValidationError nếu dữ liệu sai/trùng."""
    username = username.strip().lower()
    full_name = full_name.strip()
    student_code = student_code.strip().upper()

    if not USERNAME_RE.fullmatch(username):
        raise ValidationError("Tên đăng nhập gồm 3–64 ký tự a-z, 0-9, '.', '_' hoặc '-'.")
    if not STUDENT_CODE_RE.fullmatch(student_code):
        raise ValidationError("MSSV gồm 3–32 ký tự chữ hoặc số.")
    if not 1 <= len(full_name) <= 120:
        raise ValidationError("Họ tên không được trống và tối đa 120 ký tự.")
    if len(password) < MIN_PASSWORD_LEN:
        raise ValidationError(f"Mật khẩu tối thiểu {MIN_PASSWORD_LEN} ký tự.")
    if db.session.execute(db.select(User.id).filter_by(username=username)).first():
        raise ValidationError(f"Tên đăng nhập {username} đã tồn tại.")
    if db.session.execute(db.select(User.id).filter_by(student_code=student_code)).first():
        raise ValidationError(f"MSSV {student_code} đã tồn tại.")

    user = User(username=username, full_name=full_name, student_code=student_code, role=ROLE_STUDENT)
    user.set_password(password)
    db.session.add(user)
    return user


def enroll(classroom: Classroom, student: User) -> bool:
    """Thêm SV vào lớp. Trả False nếu SV đã có trong lớp."""
    if student.role != ROLE_STUDENT:
        raise ValidationError("Chỉ có thể thêm tài khoản sinh viên vào lớp.")
    if classroom.has_student(student.id):
        return False
    classroom.enrollments.append(Enrollment(student=student))
    return True


@dataclass
class ImportResult:
    created: list[tuple[User, str]] = field(default_factory=list)  # (user, mật khẩu cấp mới)
    enrolled: list[User] = field(default_factory=list)
    already_in_class: list[User] = field(default_factory=list)
    errors: list[tuple[int, str]] = field(default_factory=list)  # (số dòng, lý do)


def import_students_csv(classroom: Classroom, text: str) -> ImportResult:
    """Nhập SV vào lớp từ CSV có cột: student_code, full_name [, username, password].

    - SV đã có tài khoản (theo MSSV) thì chỉ thêm vào lớp.
    - SV chưa có thì tạo tài khoản; thiếu password thì sinh ngẫu nhiên và trả về để GV phát cho SV.
    Dòng lỗi được bỏ qua và báo lại; các dòng hợp lệ vẫn được nhập.
    """
    result = ImportResult()
    reader = csv.DictReader(io.StringIO(text))
    headers = {h.strip().lower() for h in (reader.fieldnames or [])}
    if not {"student_code", "full_name"} <= headers:
        raise ValidationError("File CSV phải có dòng tiêu đề với cột student_code và full_name.")

    for line_no, raw_row in enumerate(reader, start=2):
        if line_no - 1 > MAX_IMPORT_ROWS:
            result.errors.append((line_no, f"Vượt quá {MAX_IMPORT_ROWS} dòng, phần còn lại bị bỏ qua."))
            break
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        code = row.get("student_code", "").upper()
        if not code:
            result.errors.append((line_no, "Thiếu student_code."))
            continue
        try:
            student = find_student_by_code(code)
            if student is None:
                password = row.get("password") or secrets.token_urlsafe(9)
                student = create_student(
                    username=row.get("username") or code.lower(),
                    full_name=row.get("full_name", ""),
                    student_code=code,
                    password=password,
                )
                db.session.flush()
                result.created.append((student, "" if row.get("password") else password))
            if enroll(classroom, student):
                result.enrolled.append(student)
            else:
                result.already_in_class.append(student)
        except ValidationError as exc:
            result.errors.append((line_no, str(exc)))

    return result
