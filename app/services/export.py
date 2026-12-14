"""B6: tổng hợp kết quả điểm danh và xuất CSV / Excel (XLSX)."""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..clock import format_local
from ..models import AttendanceSession, Classroom

PRESENT = "Có mặt"
ABSENT = "Vắng"
LEFT_CLASS = "Có mặt (đã rời lớp)"

# Ô bắt đầu bằng các ký tự này có thể bị Excel hiểu là công thức (CSV/formula injection).
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass
class Table:
    title: str
    meta: list[tuple[str, str]]
    headers: list[str]
    rows: list[list] = field(default_factory=list)


# ---------------------------------------------------------------- tổng hợp dữ liệu

def session_table(sess: AttendanceSession, tz: str) -> Table:
    """Danh sách lớp với trạng thái Có mặt/Vắng cho một phiên."""
    by_student = {r.student_id: r for r in sess.records}
    enrolled = sess.classroom.students
    rows = []
    for i, st in enumerate(enrolled, start=1):
        rec = by_student.pop(st.id, None)
        rows.append([
            i, st.student_code, st.full_name,
            PRESENT if rec else ABSENT,
            format_local(rec.checked_at, tz, "%H:%M:%S") if rec else "",
            rec.ip if rec else "",
        ])
    # SV đã điểm danh nhưng sau đó bị xóa khỏi lớp: vẫn giữ trong kết quả.
    for rec in sorted(by_student.values(), key=lambda r: r.checked_at):
        rows.append([len(rows) + 1, rec.student.student_code, rec.student.full_name, LEFT_CLASS,
                     format_local(rec.checked_at, tz, "%H:%M:%S"), rec.ip or ""])

    present = sum(1 for r in rows if r[3] != ABSENT)
    return Table(
        title=f"Điểm danh {sess.classroom.code} – {sess.title}",
        meta=[
            ("Lớp", f"{sess.classroom.code} – {sess.classroom.name}"),
            ("Phiên", sess.title),
            ("Mã phiên", sess.id),
            ("Bắt đầu", format_local(sess.starts_at, tz)),
            ("Hết hạn", format_local(sess.expires_at, tz)),
            ("Có mặt / Sĩ số", f"{present}/{len(enrolled)}"),
        ],
        headers=["STT", "MSSV", "Họ tên", "Trạng thái", "Giờ điểm danh", "IP"],
        rows=rows,
    )


def class_summary_table(classroom: Classroom, tz: str) -> Table:
    """Ma trận sinh viên × phiên của một lớp, kèm số buổi và tỷ lệ có mặt."""
    sessions = sorted(classroom.sessions, key=lambda s: s.starts_at)
    attended = {s.id: {r.student_id for r in s.records} for s in sessions}
    headers = ["STT", "MSSV", "Họ tên"]
    headers += [f"{s.title} ({format_local(s.starts_at, tz, '%d/%m')})" for s in sessions]
    headers += ["Số buổi có mặt", "Tỷ lệ (%)"]

    rows = []
    for i, st in enumerate(classroom.students, start=1):
        marks = ["x" if st.id in attended[s.id] else "" for s in sessions]
        count = marks.count("x")
        rate = round(100 * count / len(sessions), 1) if sessions else 0.0
        rows.append([i, st.student_code, st.full_name, *marks, count, rate])

    return Table(
        title=f"Tổng hợp điểm danh lớp {classroom.code}",
        meta=[
            ("Lớp", f"{classroom.code} – {classroom.name}"),
            ("Giảng viên", classroom.lecturer.full_name),
            ("Số phiên", str(len(sessions))),
            ("Sĩ số", str(len(classroom.enrollments))),
        ],
        headers=headers,
        rows=rows,
    )


# ---------------------------------------------------------------- định dạng file

def sanitize_cell(value):
    """Chống CSV/formula injection: thêm dấu ' trước chuỗi có thể bị hiểu là công thức."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def to_csv(table: Table) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    for key, val in table.meta:
        writer.writerow([sanitize_cell(key), sanitize_cell(val)])
    writer.writerow([])
    writer.writerow(table.headers)
    for row in table.rows:
        writer.writerow([sanitize_cell(v) for v in row])
    # BOM UTF-8 để Excel trên Windows hiển thị đúng tiếng Việt.
    return buf.getvalue().encode("utf-8-sig")


def to_xlsx(table: Table) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Diem danh"
    ws.append([table.title])
    ws["A1"].font = Font(bold=True, size=14)
    for key, val in table.meta:
        ws.append([sanitize_cell(key), sanitize_cell(val)])
    ws.append([])

    header_row = ws.max_row + 1
    ws.append(table.headers)
    for cell in ws[header_row]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0D6EFD")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    absent_fill = PatternFill("solid", fgColor="F8D7DA")
    for row in table.rows:
        ws.append([sanitize_cell(v) for v in row])
        if ABSENT in row:
            for cell in ws[ws.max_row]:
                cell.fill = absent_fill

    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    for idx, header in enumerate(table.headers, start=1):
        width = max([len(str(header))] + [len(str(r[idx - 1])) for r in table.rows] + [4])
        ws.column_dimensions[get_column_letter(idx)].width = min(width + 2, 40)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def safe_filename(*parts: str) -> str:
    """Tên file ASCII: bỏ dấu tiếng Việt, chỉ giữ chữ, số, '-', '_'."""
    text = "_".join(parts).replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-") or "export"
