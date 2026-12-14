"""B4: giảng viên tạo phiên điểm danh, chiếu QR xoay vòng, theo dõi và đóng phiên."""
from datetime import timedelta

from flask import abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from .. import clock
from ..crypto.qr_token import compute_window, issue_qr_token
from ..extensions import db
from ..models import (
    ATTEMPT_REJECTED,
    SESSION_CLOSED,
    AttendanceRecord,
    AttendanceSession,
    CheckinAttempt,
)
from ..services.qr_image import make_qr_svg
from .routes import bp, lecturer_only, own_class_or_404


def own_session_or_404(session_id: str) -> AttendanceSession:
    sess = db.session.get(AttendanceSession, session_id)
    if sess is None or sess.classroom.lecturer_id != current_user.id:
        abort(404)
    return sess


def checkin_url(token: str) -> str:
    """URL nhúng trong QR. Dùng PUBLIC_BASE_URL nếu có để điện thoại trong mạng LAN mở được."""
    base = current_app.config.get("PUBLIC_BASE_URL")
    if base:
        return base.rstrip("/") + url_for("student.checkin_page", t=token)
    return url_for("student.checkin_page", t=token, _external=True)


def _parse_int(name: str, default: int, low: int, high: int, label: str) -> int:
    raw = request.form.get(name, "").strip() or str(default)
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{label} phải là số nguyên.") from None
    if not low <= value <= high:
        raise ValueError(f"{label} phải trong khoảng {low}–{high}.")
    return value


@bp.post("/classes/<int:class_id>/sessions/new")
@lecturer_only
def session_new(class_id: int):
    classroom = own_class_or_404(class_id)
    cfg = current_app.config
    title = request.form.get("title", "").strip()
    try:
        if not 1 <= len(title) <= 200:
            raise ValueError("Tiêu đề phiên không được trống và tối đa 200 ký tự.")
        minutes = _parse_int("duration_minutes", 15, 1, cfg["SESSION_MAX_MINUTES"], "Thời lượng (phút)")
        rotate = _parse_int(
            "rotate_seconds", cfg["QR_ROTATE_SECONDS"], cfg["QR_ROTATE_MIN"], cfg["QR_ROTATE_MAX"],
            "Chu kỳ đổi QR (giây)",
        )
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("lecturer.class_detail", class_id=class_id))

    now = clock.utcnow()
    sess = AttendanceSession(
        class_id=classroom.id,
        title=title,
        starts_at=now,
        expires_at=now + timedelta(minutes=minutes),
        rotate_seconds=rotate,
        created_by=current_user.id,
    )
    db.session.add(sess)
    db.session.commit()
    flash("Đã mở phiên điểm danh.", "success")
    return redirect(url_for("lecturer.session_detail", session_id=sess.id))


@bp.get("/sessions/<session_id>")
@lecturer_only
def session_detail(session_id: str):
    sess = own_session_or_404(session_id)
    records = sorted(sess.records, key=lambda r: r.checked_at)
    attempts = db.session.execute(
        db.select(CheckinAttempt)
        .filter_by(session_id=sess.id, result=ATTEMPT_REJECTED)
        .order_by(CheckinAttempt.at.desc())
        .limit(50)
    ).scalars().all()
    from ..services.export import ABSENT, session_table

    table = session_table(sess, current_app.config["DISPLAY_TZ"])
    absent = [row for row in table.rows if row[3] == ABSENT]
    return render_template(
        "lecturer/session_detail.html", sess=sess, records=records, attempts=attempts,
        table=table, absent=absent,
    )


@bp.get("/sessions/<session_id>/qr")
@lecturer_only
def session_qr(session_id: str):
    """Trả về QR của cửa sổ thời gian hiện tại (trang chiếu gọi lại khi QR sắp đổi)."""
    sess = own_session_or_404(session_id)
    now = clock.now_ts()
    if not sess.is_active(clock.to_utc_naive(now)):
        return jsonify(active=False, state=sess.state()), 410

    key = current_app.config["QR_HMAC_KEY"]
    grace = current_app.config["QR_GRACE_SECONDS"]
    token, payload = issue_qr_token(key, sess.id, sess.class_id, sess.rotate_seconds, grace, now=now)
    window_end = (compute_window(now, sess.rotate_seconds) + 1) * sess.rotate_seconds
    url = checkin_url(token)
    resp = jsonify(
        active=True,
        url=url,
        svg=make_qr_svg(url),
        window=payload["w"],
        refresh_in=round(window_end - now, 3),
        qr_expires_at=payload["exp"],
    )
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.get("/sessions/<session_id>/live")
@lecturer_only
def session_live(session_id: str):
    """Số liệu thời gian thực cho trang chiếu QR."""
    sess = own_session_or_404(session_id)
    now = clock.utcnow()
    records = db.session.execute(
        db.select(AttendanceRecord).filter_by(session_id=sess.id).order_by(AttendanceRecord.checked_at.desc())
    ).scalars().all()
    rejected = db.session.execute(
        db.select(db.func.count(CheckinAttempt.id)).filter_by(session_id=sess.id, result=ATTEMPT_REJECTED)
    ).scalar_one()
    tz_filter = current_app.jinja_env.filters["localtime"]
    resp = jsonify(
        state=sess.state(now),
        remaining_seconds=max(0, int((sess.expires_at - now).total_seconds())),
        present=len(records),
        total=len(sess.classroom.enrollments),
        rejected=rejected,
        records=[
            {
                "student_code": r.student.student_code,
                "full_name": r.student.full_name,
                "checked_at": tz_filter(r.checked_at, "%H:%M:%S"),
            }
            for r in records[:30]
        ],
    )
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/sessions/<session_id>/close")
@lecturer_only
def session_close(session_id: str):
    sess = own_session_or_404(session_id)
    if sess.status != SESSION_CLOSED:
        sess.status = SESSION_CLOSED
        sess.closed_at = clock.utcnow()
        db.session.commit()
        flash("Đã đóng phiên điểm danh.", "success")
    return redirect(url_for("lecturer.session_detail", session_id=sess.id))


# ---------------------------------------------------------------- B6: kết quả và xuất file

EXPORT_FORMATS = {
    "csv": ("text/csv; charset=utf-8", "csv"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
}


def _send_table(table, fmt: str, filename_parts: list[str]):
    from flask import Response

    from ..services.export import safe_filename, to_csv, to_xlsx

    if fmt not in EXPORT_FORMATS:
        abort(400)
    mimetype, ext = EXPORT_FORMATS[fmt]
    data = to_csv(table) if fmt == "csv" else to_xlsx(table)
    filename = f"{safe_filename(*filename_parts)}.{ext}"
    resp = Response(data, mimetype=mimetype)
    resp.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.get("/sessions/<session_id>/export")
@lecturer_only
def session_export(session_id: str):
    from ..services.export import session_table

    sess = own_session_or_404(session_id)
    table = session_table(sess, current_app.config["DISPLAY_TZ"])
    date = clock.format_local(sess.starts_at, current_app.config["DISPLAY_TZ"], "%Y%m%d-%H%M")
    return _send_table(table, request.args.get("fmt", "csv"),
                       ["diem-danh", sess.classroom.code, date])


@bp.get("/classes/<int:class_id>/report")
@lecturer_only
def class_report(class_id: int):
    from ..services.export import class_summary_table

    classroom = own_class_or_404(class_id)
    table = class_summary_table(classroom, current_app.config["DISPLAY_TZ"])
    return render_template("lecturer/class_report.html", classroom=classroom, table=table)


@bp.get("/classes/<int:class_id>/report/export")
@lecturer_only
def class_report_export(class_id: int):
    from ..services.export import class_summary_table

    classroom = own_class_or_404(class_id)
    table = class_summary_table(classroom, current_app.config["DISPLAY_TZ"])
    return _send_table(table, request.args.get("fmt", "csv"), ["tong-hop", classroom.code])
