# Kịch bản kiểm thử

Tài liệu gồm hai phần:

1. **Kiểm thử tự động** (pytest): chạy được lại bất cứ lúc nào, kết quả sinh ra trong
   [KET_QUA_KIEM_THU.md](KET_QUA_KIEM_THU.md).
2. **Kiểm thử thủ công trên giao diện**: thực hiện khi demo, chụp màn hình làm minh chứng.

## 1. Kiểm thử tự động

```bash
python -m pytest -v                 # chạy toàn bộ test
python -m scripts.test_report       # chạy test + sinh docs/KET_QUA_KIEM_THU.md
python -m scripts.demo_token        # minh họa nhanh phần mật mã trên dòng lệnh
```

Cách kiểm thử làm cho kết quả ổn định, chạy lại được:

- **Đồng hồ giả lập.** Mọi chỗ lấy thời gian đều đi qua `app/clock.py`. Fixture `frozen` cố định
  thời điểm và "tua" thời gian, nên các ca hết hạn kiểm thử được mà không phải chờ thật.
- **CSDL riêng cho từng test.** Mỗi test dùng một file SQLite trong thư mục tạm, không ảnh hưởng nhau.
- **Khóa HMAC cố định cho test** (`TEST_HMAC_KEY`), tách biệt khóa thật trong `.env`.
- **Gửi request qua Flask test client.** Request đi qua đủ đăng nhập, phân quyền và CSRF như khi
  chạy thật. Riêng CSRF có test riêng bật lại cơ chế này.

| Mã | Kịch bản | Kết quả mong đợi | File test |
|---|---|---|---|
| TC01 | QR hợp lệ | 201 `OK` | `test_checkin.py`, `test_qr_token.py` |
| TC02 | Sửa payload, giữ chữ ký | 400 `BAD_SIGNATURE` | `test_checkin.py`, `test_qr_token.py` |
| TC03 | Sửa chữ ký | 400 `BAD_SIGNATURE` | `test_checkin.py`, `test_qr_token.py` |
| TC04 | Ký bằng khóa khác | 400 `BAD_SIGNATURE` | `test_checkin.py`, `test_qr_token.py` |
| TC05 | Token sai định dạng | 400 `MALFORMED` | `test_checkin.py`, `test_qr_token.py` |
| TC06 | QR hết hạn | 410 `QR_EXPIRED` | `test_checkin.py`, `test_qr_token.py` |
| TC07 | Phiên đã đóng | 410 `SESSION_CLOSED` | `test_checkin.py` |
| TC08 | Phiên hết thời gian | 410 `SESSION_EXPIRED` | `test_checkin.py` |
| TC09 | Điểm danh lặp | 409 `DUPLICATE` | `test_checkin.py` |
| TC10 | Lặp đồng thời | 409 `DUPLICATE` (UNIQUE) | `test_checkin.py` |
| TC11 | SV không thuộc lớp | 403 `NOT_ENROLLED` | `test_checkin.py` |
| TC12 | Chưa đăng nhập | 401 / chuyển tới đăng nhập | `test_checkin.py`, `test_auth.py` |
| TC13 | Sai vai trò / sai chủ sở hữu | 403 / 404 | nhiều file |
| TC14 | Thiếu CSRF | 400 | `test_checkin.py`, `test_auth.py` |
| TC15 | Chuyển tiếp QR | **Chấp nhận** (hạn chế đã biết) | `test_checkin.py` |
| TC16 | Xuất CSV/XLSX | File đúng dữ liệu | `test_export.py` |
| TC17 | CSV injection | Ô bị vô hiệu hóa | `test_export.py` |

## 2. Kiểm thử thủ công (demo)

**Chuẩn bị**

```bash
python -m scripts.seed --reset
flask --app run run --port 5050
```

Dùng hai trình duyệt, hoặc một cửa sổ thường và một cửa sổ ẩn danh: một bên đăng nhập `gv01`,
bên kia đăng nhập `sv001` (sau đó lần lượt `sv002`, `sv007`). Mật khẩu xem trong README.

| # | Bước thực hiện | Kết quả mong đợi | Minh chứng |
|---|---|---|---|
| M1 | `gv01` mở lớp ATTT01 → nhập tiêu đề → **Mở phiên và chiếu QR** | QR hiển thị, đồng hồ đếm ngược, "Có mặt 0/6" | Ảnh trang chiếu QR |
| M2 | Chờ hết đếm ngược | QR đổi hình, mã phiên giữ nguyên | 2 ảnh QR khác nhau |
| M3 | `sv001`: điện thoại quét QR, hoặc trang **Quét QR** → dán link → **Gửi** | "✅ Điểm danh thành công"; trang GV tăng lên 1/6 | Ảnh 2 màn hình |
| M4 | `sv001` gửi lại | "❌ Bạn đã điểm danh trong phiên này rồi (DUPLICATE)" | Ảnh |
| M5 | `sv002`: dán link QR, **sửa 1 ký tự** trong phần trước dấu `.` → Gửi | `BAD_SIGNATURE` | Ảnh |
| M6 | `sv002`: dán một link QR đã chép từ hơn 30 giây trước | `QR_EXPIRED` | Ảnh |
| M7 | `sv007` (không thuộc ATTT01) gửi link QR đang chiếu | `NOT_ENROLLED`; GV thấy "Lượt bị từ chối" tăng | Ảnh |
| M8 | `gv01` bấm **Đóng phiên**; `sv002` gửi link QR vừa chép | `SESSION_CLOSED` | Ảnh |
| M9 | Trang phiên đã đóng: xem danh sách lớp, nhật ký từ chối | SV vắng tô đỏ; nhật ký có lý do và IP | Ảnh |
| M10 | Bấm **Xuất Excel** / **Xuất CSV**; vào **Tổng hợp điểm danh** của lớp | Mở được bằng Excel, tiếng Việt hiển thị đúng | Ảnh file Excel |
| M11 | `sv001` thử mở `/lecturer/` | Trang 403 | Ảnh |
| M12 | `sv002` nhận link QR **đang hiệu lực** từ `sv001` (chuyển tiếp) và gửi | **Thành công**: minh họa hạn chế; IP được ghi trong danh sách | Ảnh + giải thích |

**Kiểm thử API bằng curl (tùy chọn).** Đăng nhập trên trình duyệt, mở trang Quét QR, lấy CSRF
token trong thẻ `<meta name="csrf-token">` và cookie `session`, rồi gửi:

```bash
curl -i -b "session=<cookie>" -H "X-CSRFToken: <csrf>" -H "Content-Type: application/json" \
     -d '{"token":"<token hoặc link QR>"}' http://localhost:5050/api/checkin
```
