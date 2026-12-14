from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def role_required(*roles: str):
    """Yêu cầu đăng nhập VÀ có một trong các vai trò cho phép, nếu không trả 403."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator
