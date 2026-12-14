# Kết quả kiểm thử tự động

- Thời điểm chạy: 14/12/2026 12:59:18
- Môi trường: Python 3.14.6, Darwin x86_64
- Lệnh: `python -m pytest` (sinh bởi `python -m scripts.test_report`)
- Tổng: **103** ca kiểm thử · Đạt: **103** · Lỗi: **0**

## 1. Kết quả theo kịch bản

| Mã | Kịch bản | Cách tạo | Kết quả mong đợi | Số test | Kết quả |
|---|---|---|---|---|---|
| TC01 | QR hợp lệ | Token vừa sinh, SV thuộc lớp, phiên đang mở | 201 `OK`, có bản ghi điểm danh | 5 | ✅ Đạt |
| TC02 | QR bị sửa payload | Đổi sid/cid/exp/w/v trong payload, giữ chữ ký cũ | 400 `BAD_SIGNATURE`, không ghi điểm danh, log không gắn sid | 7 | ✅ Đạt |
| TC03 | QR bị sửa chữ ký | Lật 1 bit / cắt ngắn chữ ký | 400 `BAD_SIGNATURE` | 5 | ✅ Đạt |
| TC04 | QR giả mạo | Kẻ tấn công tự ký bằng khóa khác | 400 `BAD_SIGNATURE` | 2 | ✅ Đạt |
| TC05 | Token sai định dạng | Chuỗi rác, thiếu dấu chấm, sai base64, sai kiểu | 400 `MALFORMED` | 19 | ✅ Đạt |
| TC06 | QR hết hạn | Dùng QR sau khi quá `exp` / đã xoay qua nhiều chu kỳ | 410 `QR_EXPIRED` | 4 | ✅ Đạt |
| TC06b | QR của chu kỳ ngay trước | Quét ngay trước khi QR đổi | Vẫn chấp nhận trong dung sai | 2 | ✅ Đạt |
| TC07 | Phiên đã đóng | GV đóng phiên, SV gửi QR còn hạn | 410 `SESSION_CLOSED` | 1 | ✅ Đạt |
| TC08 | Phiên hết thời gian | QR còn hạn nhưng phiên đã quá `expires_at` | 410 `SESSION_EXPIRED` | 1 | ✅ Đạt |
| TC09 | Điểm danh lặp | Gửi lại cùng QR, hoặc QR mới của cùng phiên | 409 `DUPLICATE`, CSDL chỉ có 1 bản ghi | 1 | ✅ Đạt |
| TC10 | Điểm danh lặp đồng thời | Giả lập 2 request cùng vượt qua bước kiểm tra trùng | UNIQUE trong CSDL chặn bản ghi thứ hai → `DUPLICATE` | 1 | ✅ Đạt |
| TC11 | SV không thuộc lớp | SV lớp khác quét QR | 403 `NOT_ENROLLED` | 1 | ✅ Đạt |
| TC12 | Chưa đăng nhập | Gọi API / mở link QR khi chưa đăng nhập | 401 (API) hoặc chuyển tới đăng nhập, giữ nguyên link QR | 3 | ✅ Đạt |
| TC13 | Sai vai trò / sai chủ sở hữu | SV vào trang GV, GV điểm danh, GV khác xem lớp | 403 / 404 | 5 | ✅ Đạt |
| TC14 | Thiếu CSRF token | POST không kèm CSRF | 400 | 2 | ✅ Đạt |
| TC15 | Chuyển tiếp QR (hạn chế) | SV2 dùng QR hợp lệ SV1 gửi trong lúc còn hạn | **Được chấp nhận** – hạn chế đã biết; IP/thiết bị được ghi lại | 1 | ✅ Đạt |
| TC16 | Xuất kết quả | Xuất CSV/XLSX theo phiên và tổng hợp theo lớp | File đúng cột, đúng trạng thái Có mặt/Vắng | 3 | ✅ Đạt |
| TC17 | CSV/formula injection | Họ tên dạng `=HYPERLINK(...)` | Ô được thêm dấu `'`, Excel không thực thi | 1 | ✅ Đạt |

## 2. Chi tiết từng test

| File | Test | Kết quả | Thời gian (s) |
|---|---|---|---|
| test_auth | `test_anonymous_redirected_to_login` | ✅ PASS | 0.549 |
| test_auth | `test_app_refuses_to_start_without_hmac_key` | ✅ PASS | 0.003 |
| test_auth | `test_bad_credentials_same_generic_error[khong-ton-tai-x]` | ✅ PASS | 0.695 |
| test_auth | `test_bad_credentials_same_generic_error[sv1-sai-mat-khau]` | ✅ PASS | 0.653 |
| test_auth | `test_csrf_enforced_when_enabled` | ✅ PASS | 0.101 |
| test_auth | `test_lecturer_cannot_access_student_pages` | ✅ PASS | 0.668 |
| test_auth | `test_lecturer_login_redirects_to_lecturer_dashboard` | ✅ PASS | 0.770 |
| test_auth | `test_logout_requires_post_and_clears_session` | ✅ PASS | 0.671 |
| test_auth | `test_next_redirect_internal_allowed` | ✅ PASS | 0.664 |
| test_auth | `test_open_redirect_blocked[//evil.com]` | ✅ PASS | 0.654 |
| test_auth | `test_open_redirect_blocked[/\\evil.com]` | ✅ PASS | 0.667 |
| test_auth | `test_open_redirect_blocked[https://evil.com]` | ✅ PASS | 0.669 |
| test_auth | `test_open_redirect_blocked[javascript:alert(1)]` | ✅ PASS | 0.669 |
| test_auth | `test_student_cannot_access_lecturer_pages` | ✅ PASS | 0.664 |
| test_auth | `test_student_login_redirects_to_student_dashboard` | ✅ PASS | 0.641 |
| test_checkin | `test_api_requires_csrf_when_enabled` | ✅ PASS | 0.049 |
| test_checkin | `test_get_checkin_page_does_not_record` | ✅ PASS | 0.691 |
| test_checkin | `test_rejections_visible_to_lecturer` | ✅ PASS | 0.833 |
| test_checkin | `test_same_student_can_attend_different_sessions` | ✅ PASS | 0.675 |
| test_checkin | `test_session_not_found` | ✅ PASS | 0.704 |
| test_checkin | `test_student_history` | ✅ PASS | 0.702 |
| test_checkin | `test_tc01_valid_qr_api_with_full_url` | ✅ PASS | 0.712 |
| test_checkin | `test_tc01_valid_qr_form` | ✅ PASS | 0.715 |
| test_checkin | `test_tc02_tampered_payload` | ✅ PASS | 0.863 |
| test_checkin | `test_tc03_tampered_signature` | ✅ PASS | 0.668 |
| test_checkin | `test_tc04_forged_with_other_key` | ✅ PASS | 0.684 |
| test_checkin | `test_tc05_malformed[!!!.???]` | ✅ PASS | 0.667 |
| test_checkin | `test_tc05_malformed[12345]` | ✅ PASS | 0.684 |
| test_checkin | `test_tc05_malformed[None]` | ✅ PASS | 0.677 |
| test_checkin | `test_tc05_malformed[]` | ✅ PASS | 0.674 |
| test_checkin | `test_tc05_malformed[a.b.c]` | ✅ PASS | 0.662 |
| test_checkin | `test_tc05_malformed[abc]` | ✅ PASS | 0.790 |
| test_checkin | `test_tc05_malformed[token6]` | ✅ PASS | 0.681 |
| test_checkin | `test_tc06_qr_expired` | ✅ PASS | 0.673 |
| test_checkin | `test_tc06b_previous_window_qr_still_accepted` | ✅ PASS | 0.683 |
| test_checkin | `test_tc07_session_closed` | ✅ PASS | 0.828 |
| test_checkin | `test_tc08_session_expired_even_if_qr_fresh` | ✅ PASS | 0.693 |
| test_checkin | `test_tc09_duplicate_same_and_new_qr` | ✅ PASS | 0.809 |
| test_checkin | `test_tc10_race_condition_blocked_by_unique_constraint` | ✅ PASS | 0.693 |
| test_checkin | `test_tc11_not_enrolled` | ✅ PASS | 0.662 |
| test_checkin | `test_tc12_not_logged_in` | ✅ PASS | 0.556 |
| test_checkin | `test_tc12b_qr_link_survives_login_redirect` | ✅ PASS | 0.672 |
| test_checkin | `test_tc13_lecturer_cannot_check_in` | ✅ PASS | 0.688 |
| test_checkin | `test_tc15_forwarded_qr_is_accepted_but_logged` | ✅ PASS | 0.775 |
| test_export | `test_absent_list_on_closed_session_page` | ✅ PASS | 0.808 |
| test_export | `test_class_report_and_export` | ✅ PASS | 1.189 |
| test_export | `test_export_access_control` | ✅ PASS | 0.897 |
| test_export | `test_helpers` | ✅ PASS | 0.002 |
| test_export | `test_tc16_session_export_csv` | ✅ PASS | 0.796 |
| test_export | `test_tc16_session_export_xlsx` | ✅ PASS | 0.799 |
| test_export | `test_tc17_csv_formula_injection_neutralized` | ✅ PASS | 0.691 |
| test_lecturer | `test_add_and_remove_student` | ✅ PASS | 0.705 |
| test_lecturer | `test_add_unknown_student_shows_error` | ✅ PASS | 0.717 |
| test_lecturer | `test_create_class` | ✅ PASS | 0.668 |
| test_lecturer | `test_create_student_account` | ✅ PASS | 1.109 |
| test_lecturer | `test_create_student_rejects_weak_password_and_duplicates` | ✅ PASS | 0.792 |
| test_lecturer | `test_delete_empty_class` | ✅ PASS | 0.681 |
| test_lecturer | `test_duplicate_or_invalid_class_code_rejected` | ✅ PASS | 0.679 |
| test_lecturer | `test_import_csv` | ✅ PASS | 1.149 |
| test_lecturer | `test_import_csv_missing_columns` | ✅ PASS | 0.684 |
| test_lecturer | `test_other_lecturer_cannot_see_or_modify_class` | ✅ PASS | 0.676 |
| test_lecturer | `test_student_dashboard_lists_classes` | ✅ PASS | 0.919 |
| test_qr_token | `test_canonical_json_is_deterministic` | ✅ PASS | 0.000 |
| test_qr_token | `test_error_codes` | ✅ PASS | 0.000 |
| test_qr_token | `test_expired_token_rejected` | ✅ PASS | 0.001 |
| test_qr_token | `test_flipped_signature_bit_rejected[0]` | ✅ PASS | 0.001 |
| test_qr_token | `test_flipped_signature_bit_rejected[15]` | ✅ PASS | 0.001 |
| test_qr_token | `test_flipped_signature_bit_rejected[31]` | ✅ PASS | 0.001 |
| test_qr_token | `test_future_window_rejected` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[.sig]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[123]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[None]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[a b.cd]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[a.b.c]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[a.b]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[ab$c.def]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[abc]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[body.]` | ✅ PASS | 0.001 |
| test_qr_token | `test_malformed_tokens_rejected[token7]` | ✅ PASS | 0.001 |
| test_qr_token | `test_old_rotated_token_rejected` | ✅ PASS | 0.001 |
| test_qr_token | `test_previous_window_still_accepted_within_grace` | ✅ PASS | 0.001 |
| test_qr_token | `test_short_key_refused` | ✅ PASS | 0.000 |
| test_qr_token | `test_signature_checked_before_payload_is_parsed` | ✅ PASS | 0.001 |
| test_qr_token | `test_signature_is_standard_hmac_sha256` | ✅ PASS | 0.001 |
| test_qr_token | `test_tampered_payload_rejected[cid-8]` | ✅ PASS | 0.001 |
| test_qr_token | `test_tampered_payload_rejected[exp-9999999999]` | ✅ PASS | 0.001 |
| test_qr_token | `test_tampered_payload_rejected[sid-phien-khac]` | ✅ PASS | 0.001 |
| test_qr_token | `test_tampered_payload_rejected[v-2]` | ✅ PASS | 0.001 |
| test_qr_token | `test_tampered_payload_rejected[w-0]` | ✅ PASS | 0.001 |
| test_qr_token | `test_token_signed_with_other_key_rejected` | ✅ PASS | 0.001 |
| test_qr_token | `test_tokens_rotate_and_are_unique` | ✅ PASS | 0.001 |
| test_qr_token | `test_truncated_signature_rejected` | ✅ PASS | 0.001 |
| test_qr_token | `test_valid_token_roundtrip` | ✅ PASS | 0.001 |
| test_qr_token | `test_validly_signed_but_wrong_schema_is_malformed` | ✅ PASS | 0.001 |
| test_sessions | `test_class_with_sessions_cannot_be_deleted` | ✅ PASS | 0.649 |
| test_sessions | `test_invalid_session_input_rejected` | ✅ PASS | 0.740 |
| test_sessions | `test_lecturer_creates_session` | ✅ PASS | 0.816 |
| test_sessions | `test_live_and_detail_pages` | ✅ PASS | 0.729 |
| test_sessions | `test_no_qr_for_closed_or_expired_session` | ✅ PASS | 0.800 |
| test_sessions | `test_qr_endpoint_returns_signed_rotating_token` | ✅ PASS | 0.763 |
| test_sessions | `test_qr_url_uses_public_base_url` | ✅ PASS | 0.800 |
| test_sessions | `test_session_access_control` | ✅ PASS | 0.821 |
