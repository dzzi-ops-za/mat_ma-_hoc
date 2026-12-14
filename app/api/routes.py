"""API JSON cho trang quét QR (và cho kiểm thử bằng curl/Postman).

POST /api/checkin   body: {"token": "<token trong QR hoặc cả URL>"}
Header: X-CSRFToken (lấy từ thẻ meta trên trang), cookie phiên đăng nhập.
"""
from functools import wraps
from urllib.parse import parse_qs, urlsplit

from flask import Blueprint, jsonify, request
from flask_login import current_user

from ..models import ROLE_STUDENT
from ..services.checkin import process_checkin

bp = Blueprint("api", __name__, url_prefix="/api")


def api_student_required(view):
    """Như role_required nhưng trả JSON 401/403 thay vì chuyển hướng tới trang đăng nhập."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return jsonify(ok=False, code="NOT_AUTHENTICATED", message="Vui lòng đăng nhập."), 401
        if current_user.role != ROLE_STUDENT:
            return jsonify(ok=False, code="FORBIDDEN", message="Chỉ sinh viên được điểm danh."), 403
        return view(*args, **kwargs)

    return wrapper


def extract_token(raw) -> str:
    """Chấp nhận token thuần hoặc nguyên URL trong QR (lấy tham số t)."""
    if not isinstance(raw, str):
        return ""
    raw = raw.strip()
    if raw.startswith(("http://", "https://")):
        return (parse_qs(urlsplit(raw).query).get("t") or [""])[0]
    return raw


@bp.post("/checkin")
@api_student_required
def checkin():
    data = request.get_json(silent=True) or {}
    result = process_checkin(
        current_user,
        extract_token(data.get("token")),
        ip=request.remote_addr,
        user_agent=request.headers.get("User-Agent"),
    )
    body = {"ok": result.ok, "code": result.code, "message": result.message}
    if result.session is not None and result.ok:
        body.update(session_title=result.session.title, class_code=result.session.classroom.code)
    return jsonify(body), result.http_status
