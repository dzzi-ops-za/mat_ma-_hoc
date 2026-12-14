"""Mô hình dữ liệu.

Ràng buộc quan trọng: UNIQUE(session_id, student_id) trên attendance_records
là lớp chặn cuối cùng chống điểm danh lặp (kể cả khi 2 request đến đồng thời).
"""
import uuid
from datetime import datetime

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from .clock import utcnow
from .extensions import db, login_manager

ROLE_LECTURER = "lecturer"
ROLE_STUDENT = "student"

SESSION_OPEN = "OPEN"
SESSION_CLOSED = "CLOSED"

ATTEMPT_OK = "OK"
ATTEMPT_REJECTED = "REJECTED"

# Hash giả dùng khi username không tồn tại, để thời gian phản hồi đăng nhập
# không tiết lộ tài khoản nào có thật.
_DUMMY_PASSWORD_HASH = generate_password_hash("dummy-password-for-timing")


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ('{ROLE_LECTURER}', '{ROLE_STUDENT}')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16))
    student_code: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    enrollments: Mapped[list["Enrollment"]] = relationship(
        back_populates="student", cascade="all, delete-orphan"
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_lecturer(self) -> bool:
        return self.role == ROLE_LECTURER

    @property
    def is_student(self) -> bool:
        return self.role == ROLE_STUDENT


def verify_login(username: str, password: str) -> User | None:
    """Trả về user nếu đúng thông tin; luôn chạy một lần kiểm tra hash để chống dò tài khoản."""
    user = db.session.execute(
        db.select(User).filter_by(username=username)
    ).scalar_one_or_none()
    if user is None:
        check_password_hash(_DUMMY_PASSWORD_HASH, password)
        return None
    return user if user.check_password(password) else None


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class Classroom(db.Model):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    lecturer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    lecturer: Mapped[User] = relationship()
    enrollments: Mapped[list["Enrollment"]] = relationship(
        back_populates="classroom", cascade="all, delete-orphan"
    )
    sessions: Mapped[list["AttendanceSession"]] = relationship(
        back_populates="classroom",
        cascade="all, delete-orphan",
        order_by="AttendanceSession.starts_at.desc()",
    )

    @property
    def students(self) -> list[User]:
        return sorted((e.student for e in self.enrollments), key=lambda u: u.student_code or "")

    def has_student(self, student_id: int) -> bool:
        return any(e.student_id == student_id for e in self.enrollments)


class Enrollment(db.Model):
    __tablename__ = "enrollments"

    class_id: Mapped[int] = mapped_column(
        ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    enrolled_at: Mapped[datetime] = mapped_column(default=utcnow)

    classroom: Mapped[Classroom] = relationship(back_populates="enrollments")
    student: Mapped[User] = relationship(back_populates="enrollments")


class AttendanceSession(db.Model):
    __tablename__ = "attendance_sessions"
    __table_args__ = (
        CheckConstraint(f"status IN ('{SESSION_OPEN}', '{SESSION_CLOSED}')", name="ck_session_status"),
        CheckConstraint("rotate_seconds BETWEEN 5 AND 300", name="ck_session_rotate"),
        CheckConstraint("expires_at > starts_at", name="ck_session_time"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(16), default=SESSION_OPEN)
    rotate_seconds: Mapped[int] = mapped_column(default=20)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(nullable=True)

    classroom: Mapped[Classroom] = relationship(back_populates="sessions")
    records: Mapped[list["AttendanceRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )

    def state(self, now: datetime | None = None) -> str:
        """Trạng thái hiển thị: ACTIVE / PENDING / EXPIRED / CLOSED."""
        now = now or utcnow()
        if self.status == SESSION_CLOSED:
            return "CLOSED"
        if now < self.starts_at:
            return "PENDING"
        if now > self.expires_at:
            return "EXPIRED"
        return "ACTIVE"

    def is_active(self, now: datetime | None = None) -> bool:
        return self.state(now) == "ACTIVE"


class AttendanceRecord(db.Model):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_record_session_student"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    checked_at: Mapped[datetime] = mapped_column(default=utcnow)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)

    session: Mapped[AttendanceSession] = relationship(back_populates="records")
    student: Mapped[User] = relationship()


class CheckinAttempt(db.Model):
    """Nhật ký MỌI lần thử điểm danh (cả thành công lẫn bị từ chối) để kiểm tra/kiểm thử."""

    __tablename__ = "checkin_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    at: Mapped[datetime] = mapped_column(default=utcnow)
    result: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped[User | None] = relationship()
