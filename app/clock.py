"""Nguồn thời gian duy nhất của ứng dụng (kiểm thử có thể thay thế bằng monkeypatch)."""
import time
from datetime import datetime, timezone


def now_ts() -> float:
    """Unix timestamp hiện tại (giây)."""
    return time.time()


def to_utc_naive(ts: float) -> datetime:
    return datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)


def utcnow() -> datetime:
    """Thời điểm hiện tại theo UTC, dạng naive (SQLite không lưu múi giờ)."""
    return to_utc_naive(now_ts())
