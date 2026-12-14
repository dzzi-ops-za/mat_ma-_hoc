import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Flask, render_template

from config import Config

from .extensions import csrf, db, login_manager


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)

    os.makedirs(app.instance_path, exist_ok=True)
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        db_path = os.path.join(app.instance_path, "attendance.db")
        app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"

    _check_secrets(app)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from . import models  # noqa: F401  (đăng ký model + user_loader)
    from .api.routes import bp as api_bp
    from .auth.routes import bp as auth_bp
    from .lecturer.routes import bp as lecturer_bp
    from .student.routes import bp as student_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(lecturer_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(api_bp)

    _register_error_handlers(app)
    _register_template_filters(app)

    with app.app_context():
        db.create_all()

    return app


def _check_secrets(app: Flask) -> None:
    hint = "Chạy `python -m scripts.gen_env` để tạo file .env với khóa ngẫu nhiên."
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(f"Thiếu SECRET_KEY. {hint}")
    key = app.config.get("QR_HMAC_KEY")
    if not isinstance(key, bytes) or len(key) < 32:
        raise RuntimeError(f"Thiếu hoặc sai QR_HMAC_KEY (cần >= 32 byte). {hint}")


def _register_error_handlers(app: Flask) -> None:
    messages = {
        400: "Yêu cầu không hợp lệ.",
        403: "Bạn không có quyền truy cập trang này.",
        404: "Không tìm thấy trang hoặc dữ liệu.",
        413: "File tải lên quá lớn.",
    }

    def make_handler(code):
        def handler(_err):
            return render_template("error.html", code=code, message=messages[code]), code

        return handler

    for code in messages:
        app.register_error_handler(code, make_handler(code))


def _register_template_filters(app: Flask) -> None:
    tz = ZoneInfo(app.config["DISPLAY_TZ"])

    @app.template_filter("localtime")
    def localtime(value: datetime | None, fmt: str = "%d/%m/%Y %H:%M:%S") -> str:
        """Thời gian lưu trong CSDL là UTC; đổi sang múi giờ hiển thị (mặc định giờ Việt Nam)."""
        if value is None:
            return ""
        return value.replace(tzinfo=timezone.utc).astimezone(tz).strftime(fmt)
