from flask import Blueprint, render_template, request
from flask_login import current_user

from ..auth.decorators import role_required
from ..extensions import db
from ..models import ROLE_STUDENT, AttendanceRecord
from ..services.checkin import process_checkin

bp = Blueprint("student", __name__, url_prefix="/student")

student_only = role_required(ROLE_STUDENT)


@bp.get("/")
@student_only
def dashboard():
    classes = sorted((e.classroom for e in current_user.enrollments), key=lambda c: c.code)
    history = db.session.execute(
        db.select(AttendanceRecord)
        .filter_by(student_id=current_user.id)
        .order_by(AttendanceRecord.checked_at.desc())
        .limit(50)
    ).scalars().all()
    return render_template("student/dashboard.html", classes=classes, history=history)


@bp.get("/scan")
@student_only
def scan():
    """Quét QR bằng camera trong trình duyệt (cần HTTPS hoặc localhost) hoặc dán mã thủ công."""
    return render_template("student/scan.html")


@bp.get("/checkin")
@student_only
def checkin_page():
    """Đích của URL trong QR. GET không ghi dữ liệu; SV bấm xác nhận để gửi POST (có CSRF)."""
    return render_template("student/checkin_confirm.html", token=request.args.get("t", ""))


@bp.post("/checkin")
@student_only
def checkin_submit():
    result = process_checkin(
        current_user,
        request.form.get("token", ""),
        ip=request.remote_addr,
        user_agent=request.headers.get("User-Agent"),
    )
    return render_template("student/checkin_result.html", result=result), result.http_status
