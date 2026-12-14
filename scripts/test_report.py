"""B7: chạy toàn bộ pytest và sinh báo cáo kết quả kiểm thử dạng Markdown.

Chạy: python -m scripts.test_report
Kết quả: docs/KET_QUA_KIEM_THU.md (đính kèm vào báo cáo kỹ thuật).
"""
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "KET_QUA_KIEM_THU.md"

# (Mã, Kịch bản, Cách tạo dữ liệu, Kết quả mong đợi, [các test tự động kiểm chứng])
TEST_CASES = [
    ("TC01", "QR hợp lệ", "Token vừa sinh, SV thuộc lớp, phiên đang mở",
     "201 `OK`, có bản ghi điểm danh",
     ["test_tc01_valid_qr_form", "test_tc01_valid_qr_api_with_full_url", "test_valid_token_roundtrip",
      "test_signature_is_standard_hmac_sha256", "test_get_checkin_page_does_not_record"]),
    ("TC02", "QR bị sửa payload", "Đổi sid/cid/exp/w/v trong payload, giữ chữ ký cũ",
     "400 `BAD_SIGNATURE`, không ghi điểm danh, log không gắn sid",
     ["test_tc02_tampered_payload", "test_tampered_payload_rejected",
      "test_signature_checked_before_payload_is_parsed"]),
    ("TC03", "QR bị sửa chữ ký", "Lật 1 bit / cắt ngắn chữ ký",
     "400 `BAD_SIGNATURE`",
     ["test_tc03_tampered_signature", "test_flipped_signature_bit_rejected", "test_truncated_signature_rejected"]),
    ("TC04", "QR giả mạo", "Kẻ tấn công tự ký bằng khóa khác",
     "400 `BAD_SIGNATURE`",
     ["test_tc04_forged_with_other_key", "test_token_signed_with_other_key_rejected"]),
    ("TC05", "Token sai định dạng", "Chuỗi rác, thiếu dấu chấm, sai base64, sai kiểu",
     "400 `MALFORMED`",
     ["test_tc05_malformed", "test_malformed_tokens_rejected", "test_validly_signed_but_wrong_schema_is_malformed"]),
    ("TC06", "QR hết hạn", "Dùng QR sau khi quá `exp` / đã xoay qua nhiều chu kỳ",
     "410 `QR_EXPIRED`",
     ["test_tc06_qr_expired", "test_expired_token_rejected", "test_old_rotated_token_rejected",
      "test_future_window_rejected"]),
    ("TC06b", "QR của chu kỳ ngay trước", "Quét ngay trước khi QR đổi",
     "Vẫn chấp nhận trong dung sai",
     ["test_tc06b_previous_window_qr_still_accepted", "test_previous_window_still_accepted_within_grace"]),
    ("TC07", "Phiên đã đóng", "GV đóng phiên, SV gửi QR còn hạn",
     "410 `SESSION_CLOSED`", ["test_tc07_session_closed"]),
    ("TC08", "Phiên hết thời gian", "QR còn hạn nhưng phiên đã quá `expires_at`",
     "410 `SESSION_EXPIRED`", ["test_tc08_session_expired_even_if_qr_fresh"]),
    ("TC09", "Điểm danh lặp", "Gửi lại cùng QR, hoặc QR mới của cùng phiên",
     "409 `DUPLICATE`, CSDL chỉ có 1 bản ghi", ["test_tc09_duplicate_same_and_new_qr"]),
    ("TC10", "Điểm danh lặp đồng thời", "Giả lập 2 request cùng vượt qua bước kiểm tra trùng",
     "UNIQUE trong CSDL chặn bản ghi thứ hai → `DUPLICATE`",
     ["test_tc10_race_condition_blocked_by_unique_constraint"]),
    ("TC11", "SV không thuộc lớp", "SV lớp khác quét QR",
     "403 `NOT_ENROLLED`", ["test_tc11_not_enrolled"]),
    ("TC12", "Chưa đăng nhập", "Gọi API / mở link QR khi chưa đăng nhập",
     "401 (API) hoặc chuyển tới đăng nhập, giữ nguyên link QR",
     ["test_tc12_not_logged_in", "test_tc12b_qr_link_survives_login_redirect", "test_anonymous_redirected_to_login"]),
    ("TC13", "Sai vai trò / sai chủ sở hữu", "SV vào trang GV, GV điểm danh, GV khác xem lớp",
     "403 / 404", ["test_tc13_lecturer_cannot_check_in", "test_student_cannot_access_lecturer_pages",
                   "test_session_access_control", "test_other_lecturer_cannot_see_or_modify_class",
                   "test_export_access_control"]),
    ("TC14", "Thiếu CSRF token", "POST không kèm CSRF",
     "400", ["test_api_requires_csrf_when_enabled", "test_csrf_enforced_when_enabled"]),
    ("TC15", "Chuyển tiếp QR (hạn chế)", "SV2 dùng QR hợp lệ SV1 gửi trong lúc còn hạn",
     "**Được chấp nhận** – hạn chế đã biết; IP/thiết bị được ghi lại",
     ["test_tc15_forwarded_qr_is_accepted_but_logged"]),
    ("TC16", "Xuất kết quả", "Xuất CSV/XLSX theo phiên và tổng hợp theo lớp",
     "File đúng cột, đúng trạng thái Có mặt/Vắng", ["test_tc16_session_export_csv", "test_tc16_session_export_xlsx",
                                                     "test_class_report_and_export"]),
    ("TC17", "CSV/formula injection", "Họ tên dạng `=HYPERLINK(...)`",
     "Ô được thêm dấu `'`, Excel không thực thi", ["test_tc17_csv_formula_injection_neutralized"]),
]


def run_pytest(xml_path: Path) -> int:
    cmd = [sys.executable, "-m", "pytest", "-q", f"--junitxml={xml_path}", "-p", "no:cacheprovider"]
    return subprocess.run(cmd, cwd=ROOT).returncode


def parse_results(xml_path: Path):
    """Trả về {tên test (bỏ tham số): [(tên đầy đủ, file, trạng thái, thời gian)]}."""
    results = defaultdict(list)
    for case in ET.parse(xml_path).getroot().iter("testcase"):
        name = case.get("name")
        module = case.get("classname", "").rsplit(".", 1)[-1]
        if case.find("failure") is not None or case.find("error") is not None:
            status = "FAIL"
        elif case.find("skipped") is not None:
            status = "SKIP"
        else:
            status = "PASS"
        results[name.split("[")[0]].append((name, module, status, float(case.get("time", 0))))
    return results


def build_report(results) -> str:
    all_cases = [c for cases in results.values() for c in cases]
    passed = sum(1 for c in all_cases if c[2] == "PASS")
    failed = sum(1 for c in all_cases if c[2] == "FAIL")
    lines = [
        "# Kết quả kiểm thử tự động",
        "",
        f"- Thời điểm chạy: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        f"- Môi trường: Python {platform.python_version()}, {platform.system()} {platform.machine()}",
        f"- Lệnh: `python -m pytest` (sinh bởi `python -m scripts.test_report`)",
        f"- Tổng: **{len(all_cases)}** ca kiểm thử · Đạt: **{passed}** · Lỗi: **{failed}**",
        "",
        "## 1. Kết quả theo kịch bản",
        "",
        "| Mã | Kịch bản | Cách tạo | Kết quả mong đợi | Số test | Kết quả |",
        "|---|---|---|---|---|---|",
    ]
    for code, title, how, expected, tests in TEST_CASES:
        cases = [c for t in tests for c in results.get(t, [])]
        missing = [t for t in tests if t not in results]
        if missing:
            verdict = "⚠️ thiếu test: " + ", ".join(missing)
        elif all(c[2] == "PASS" for c in cases):
            verdict = "✅ Đạt"
        else:
            verdict = "❌ Lỗi"
        lines.append(f"| {code} | {title} | {how} | {expected} | {len(cases)} | {verdict} |")

    lines += ["", "## 2. Chi tiết từng test", "", "| File | Test | Kết quả | Thời gian (s) |", "|---|---|---|---|"]
    for name, module, status, secs in sorted(all_cases, key=lambda c: (c[1], c[0])):
        icon = {"PASS": "✅", "FAIL": "❌", "SKIP": "⏭️"}[status]
        safe_name = name.replace("|", "\\|")
        lines.append(f"| {module} | `{safe_name}` | {icon} {status} | {secs:.3f} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = Path(tmp) / "junit.xml"
        code = run_pytest(xml_path)
        results = parse_results(xml_path)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(build_report(results), encoding="utf-8")
    print(f"Đã ghi {OUTPUT.relative_to(ROOT)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
