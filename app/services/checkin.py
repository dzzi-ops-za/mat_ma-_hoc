"""B5: xác minh yêu cầu điểm danh ở máy chủ.

Thứ tự kiểm tra (dừng ở bước lỗi đầu tiên, mọi lượt đều ghi vào checkin_attempts):

  1. Cấu trúc token + chữ ký HMAC-SHA256        -> MALFORMED / BAD_SIGNATURE
     (chưa xác minh chữ ký thì KHÔNG đọc sid, kể cả để ghi log)
  2. Phiên trong payload tồn tại, đúng lớp       -> SESSION_NOT_FOUND / CLASS_MISMATCH
  3. QR còn hạn theo chu kỳ xoay của phiên       -> QR_EXPIRED
  4. Trạng thái và thời hạn của phiên            -> SESSION_CLOSED / SESSION_NOT_STARTED / SESSION_EXPIRED
  5. Sinh viên thuộc lớp                         -> NOT_ENROLLED
  6. Chưa điểm danh trong phiên                  -> DUPLICATE
     (kiểm tra trước để báo lỗi rõ ràng; ràng buộc UNIQUE trong CSDL là chốt chặn cuối khi có race)

Danh tính sinh viên lấy từ phiên đăng nhập, không bao giờ lấy từ QR.
"""
from dataclasses import dataclass

from flask import current_app
from sqlalchemy.exc import IntegrityError

from .. import clock
from ..crypto.qr_token import TokenError, check_freshness, verify_signature
from ..extensions import db
from ..models import (
    ATTEMPT_OK,
    ATTEMPT_REJECTED,
    SESSION_OPEN,
    AttendanceRecord,
    AttendanceSession,
    CheckinAttempt,
    User,
)

MESSAGES = {
    "OK": "Điểm danh thành công.",
    "MALFORMED": "Mã QR không đúng định dạng.",
    "BAD_SIGNATURE": "Mã QR không hợp lệ: dữ liệu đã bị sửa hoặc giả mạo.",
    "QR_EXPIRED": "Mã QR đã hết hạn. Hãy quét mã đang hiển thị trên màn hình.",
    "SESSION_NOT_FOUND": "Không tìm thấy phiên điểm danh.",
    "CLASS_MISMATCH": "Mã QR không khớp với lớp của phiên.",
    "SESSION_CLOSED": "Phiên điểm danh đã đóng.",
    "SESSION_NOT_STARTED": "Phiên điểm danh chưa bắt đầu.",
    "SESSION_EXPIRED": "Phiên điểm danh đã hết thời gian.",
    "NOT_ENROLLED": "Bạn không thuộc lớp của phiên điểm danh này.",
    "DUPLICATE": "Bạn đã điểm danh trong phiên này rồi.",
}

HTTP_STATUS = {
    "OK": 201,
    "MALFORMED": 400,
    "BAD_SIGNATURE": 400,
    "QR_EXPIRED": 410,
    "SESSION_NOT_FOUND": 404,
    "CLASS_MISMATCH": 400,
    "SESSION_CLOSED": 410,
    "SESSION_NOT_STARTED": 409,
    "SESSION_EXPIRED": 410,
    "NOT_ENROLLED": 403,
    "DUPLICATE": 409,
}


@dataclass
class CheckinResult:
    code: str
    session: AttendanceSession | None = None
    record: AttendanceRecord | None = None

    @property
    def ok(self) -> bool:
        return self.code == "OK"

    @property
    def message(self) -> str:
        return MESSAGES[self.code]

    @property
    def http_status(self) -> int:
        return HTTP_STATUS[self.code]


def already_checked_in(session_id: str, student_id: int) -> bool:
    return db.session.execute(
        db.select(AttendanceRecord.id).filter_by(session_id=session_id, student_id=student_id)
    ).first() is not None


def _log(user: User, session_id: str | None, code: str, ip: str | None) -> None:
    db.session.add(
        CheckinAttempt(
            user_id=user.id,
            session_id=session_id,
            at=clock.utcnow(),
            result=ATTEMPT_OK if code == "OK" else ATTEMPT_REJECTED,
            reason=code,
            ip=ip,
        )
    )


def _reject(user: User, code: str, ip: str | None, sess: AttendanceSession | None = None,
            session_id: str | None = None) -> CheckinResult:
    _log(user, sess.id if sess else session_id, code, ip)
    db.session.commit()
    return CheckinResult(code=code, session=sess)


def process_checkin(user: User, token, ip: str | None = None, user_agent: str | None = None) -> CheckinResult:
    now_ts = clock.now_ts()
    now = clock.to_utc_naive(now_ts)

    # 1. Chữ ký HMAC
    try:
        payload = verify_signature(current_app.config["QR_HMAC_KEY"], token)
    except TokenError as exc:
        return _reject(user, exc.code, ip)

    # 2. Phiên tồn tại và khớp lớp
    sess = db.session.get(AttendanceSession, payload["sid"])
    if sess is None:
        return _reject(user, "SESSION_NOT_FOUND", ip, session_id=payload["sid"][:36])
    if sess.class_id != payload["cid"]:
        return _reject(user, "CLASS_MISMATCH", ip, sess)

    # 3. Độ mới của QR (theo chu kỳ xoay của chính phiên đó)
    try:
        check_freshness(payload, sess.rotate_seconds, now=now_ts)
    except TokenError as exc:
        return _reject(user, exc.code, ip, sess)

    # 4. Trạng thái và thời hạn phiên
    if sess.status != SESSION_OPEN:
        return _reject(user, "SESSION_CLOSED", ip, sess)
    if now < sess.starts_at:
        return _reject(user, "SESSION_NOT_STARTED", ip, sess)
    if now > sess.expires_at:
        return _reject(user, "SESSION_EXPIRED", ip, sess)

    # 5. Thuộc lớp
    if not sess.classroom.has_student(user.id):
        return _reject(user, "NOT_ENROLLED", ip, sess)

    # 6. Chống điểm danh lặp
    if already_checked_in(sess.id, user.id):
        return _reject(user, "DUPLICATE", ip, sess)

    record = AttendanceRecord(
        session_id=sess.id,
        student_id=user.id,
        checked_at=now,
        ip=ip,
        user_agent=(user_agent or "")[:255] or None,
    )
    db.session.add(record)
    _log(user, sess.id, "OK", ip)
    try:
        db.session.commit()
    except IntegrityError:
        # Hai request cùng lúc đều qua bước kiểm tra trên; UNIQUE trong CSDL chặn bản ghi thứ hai.
        db.session.rollback()
        return _reject(user, "DUPLICATE", ip, db.session.get(AttendanceSession, payload["sid"]))
    return CheckinResult(code="OK", session=sess, record=record)
