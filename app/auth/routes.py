from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..models import ROLE_LECTURER, verify_login

bp = Blueprint("auth", __name__)


def home_url(user) -> str:
    return url_for("lecturer.dashboard" if user.role == ROLE_LECTURER else "student.dashboard")


def safe_next_url(target: str | None) -> str | None:
    """Chỉ chấp nhận đường dẫn nội bộ dạng /abc để chống open redirect."""
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    return target


@bp.get("/")
def index():
    if current_user.is_authenticated:
        return redirect(home_url(current_user))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(home_url(current_user))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        user = verify_login(username, password)
        if user is None:
            flash("Sai tên đăng nhập hoặc mật khẩu.", "danger")
            return render_template("auth/login.html", username=username), 401

        session.clear()  # bỏ dữ liệu phiên cũ trước khi đăng nhập (chống session fixation)
        login_user(user)
        return redirect(safe_next_url(request.args.get("next")) or home_url(user))

    return render_template("auth/login.html", username="")


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    flash("Đã đăng xuất.", "info")
    return redirect(url_for("auth.login"))
