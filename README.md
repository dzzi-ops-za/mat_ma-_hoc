# Hệ thống điểm danh sinh viên bằng QR có xác thực HMAC-SHA256

Website Flask có hai vai trò: **giảng viên** và **sinh viên**. QR chứa thông tin phiên
điểm danh và thẻ **HMAC-SHA256** do máy chủ ký. Máy chủ xác minh chữ ký, thời hạn,
trạng thái phiên và chặn điểm danh lặp.

Tài liệu:
- [Báo cáo kỹ thuật](docs/BAO_CAO_KY_THUAT.md)
- [Kịch bản kiểm thử](docs/KICH_BAN_KIEM_THU.md)
- [Kết quả kiểm thử](docs/KET_QUA_KIEM_THU.md)

## 1. Yêu cầu
- Python 3.11 trở lên (đã thử trên 3.14)
- macOS / Linux / Windows

## 2. Cài đặt

```bash
cd qr-attendance
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.gen_env          # tạo .env với SECRET_KEY và QR_HMAC_KEY ngẫu nhiên
python -m scripts.seed             # tạo dữ liệu mẫu
```

## 3. Chạy ứng dụng

```bash
flask --app run run --port 5050
```

Mở http://localhost:5050

| Vai trò | Tài khoản | Mật khẩu |
|---|---|---|
| Giảng viên | `gv01`, `gv02` | `Lecturer@123` |
| Sinh viên | `sv001` … `sv010` | `Student@123` |

Tài khoản mẫu chỉ dùng cho môi trường phát triển. Xóa và tạo lại dữ liệu: `python -m scripts.seed --reset`.

## 4. Kiểm thử

```bash
python -m pytest -v                 # 103 test tự động
python -m scripts.test_report       # chạy test và sinh docs/KET_QUA_KIEM_THU.md
python -m scripts.demo_token        # minh họa: QR hợp lệ, bị sửa, giả mạo, hết hạn, sai định dạng
```

## 4b. Demo với điện thoại thật (cùng mạng Wi-Fi)

1. Xem IP máy tính, ví dụ `192.168.1.10`.
2. Thêm vào `.env`: `PUBLIC_BASE_URL=http://192.168.1.10:5050`
3. Chạy: `flask --app run run --host 0.0.0.0 --port 5050`
4. Giảng viên đăng nhập trên máy tính → mở lớp → **Mở phiên và chiếu QR**.
5. Sinh viên dùng **ứng dụng camera** của điện thoại quét QR → mở link → đăng nhập → bấm **Điểm danh**.

Trang "Quét QR" trong web (dùng camera trên trình duyệt) chỉ chạy qua HTTPS hoặc localhost. Muốn dùng nó
trong LAN, chạy HTTPS, ví dụ `pip install cryptography` rồi `flask --app run run --host 0.0.0.0 --port 5050 --cert=adhoc`,
đặt `PUBLIC_BASE_URL=https://...` và `SESSION_COOKIE_SECURE=1`.

## 4c. Luồng điểm danh

```
GV mở phiên ─► GET /lecturer/sessions/<sid>/qr (gọi lại mỗi chu kỳ) ─► token HMAC mới ─► QR (SVG)
SV quét QR ─► GET /student/checkin?t=<token> (chưa đăng nhập → /login?next=…) ─► bấm "Điểm danh"
          ─► POST /student/checkin hoặc POST /api/checkin (cookie phiên + CSRF)
Máy chủ: chữ ký HMAC → phiên tồn tại, đúng lớp → QR còn hạn → phiên OPEN, trong thời hạn
         → SV thuộc lớp → chưa điểm danh (UNIQUE trong CSDL) → ghi attendance_records
Mọi lượt (kể cả bị từ chối) ghi vào checkin_attempts kèm lý do và IP.
```

| Mã kết quả | HTTP | Ý nghĩa |
|---|---|---|
| `OK` | 201 | Điểm danh thành công |
| `MALFORMED` | 400 | Token sai định dạng |
| `BAD_SIGNATURE` | 400 | QR bị sửa hoặc giả mạo |
| `QR_EXPIRED` | 410 | QR đã quá chu kỳ xoay |
| `SESSION_NOT_FOUND` / `CLASS_MISMATCH` | 404 / 400 | Phiên không tồn tại / không khớp lớp |
| `SESSION_CLOSED` / `SESSION_EXPIRED` / `SESSION_NOT_STARTED` | 410 / 410 / 409 | Phiên đã đóng / hết giờ / chưa bắt đầu |
| `NOT_ENROLLED` | 403 | SV không thuộc lớp |
| `DUPLICATE` | 409 | Đã điểm danh trong phiên này |

## 4d. Kết quả và xuất file
- Trang phiên đã đóng hoặc hết hạn hiện danh sách lớp (người vắng tô đỏ) và nhật ký các lượt bị từ chối.
- **Xuất Excel / Xuất CSV** theo từng phiên: STT, MSSV, họ tên, trạng thái, giờ điểm danh, IP.
- **Tổng hợp điểm danh** theo lớp: bảng sinh viên × phiên, số buổi có mặt, tỷ lệ %; xuất được Excel/CSV.
- File CSV có BOM UTF-8 để Excel hiển thị đúng tiếng Việt. Các ô bắt đầu bằng `= + - @` được thêm
  dấu `'` để chống formula injection.

## 5. Cấu trúc thư mục

```
app/
  __init__.py          create_app(), kiểm tra khóa bí mật khi khởi động
  models.py            users, classes, enrollments, attendance_sessions,
                       attendance_records (UNIQUE session+student), checkin_attempts
  clock.py             nguồn thời gian chung (test có thể "tua" thời gian)
  crypto/qr_token.py   ký / xác minh token QR (HMAC-SHA256)
  services/checkin.py  các bước xác minh điểm danh + ghi nhật ký
  services/qr_image.py sinh QR dạng SVG ở máy chủ
  services/export.py   bảng có mặt/vắng, tổng hợp lớp, xuất CSV/XLSX
  api/routes.py        POST /api/checkin (JSON)
  auth/                đăng nhập, đăng xuất, decorator role_required
  lecturer/            quản lý lớp, sinh viên, nhập CSV; sessions.py: phiên + chiếu QR
  student/             trang sinh viên, quét QR, xác nhận điểm danh
  services/students.py nghiệp vụ tạo SV, thêm vào lớp, nhập CSV
  templates/           giao diện Jinja2 + Bootstrap
scripts/               gen_env, seed, demo_token, test_report
docs/                  báo cáo kỹ thuật, kịch bản kiểm thử, kết quả kiểm thử
samples/               file CSV mẫu
tests/                 pytest
```

## 6. Định dạng token QR

```
token   = B64URL(payload) "." B64URL(HMAC_SHA256(K, B64URL(payload)))
payload = {"v":1,"sid":"<uuid phiên>","cid":<id lớp>,"w":<cửa sổ>,"exp":<unix>,"n":"<nonce>"}
```

- `w = floor(now / QR_ROTATE_SECONDS)`: QR đổi sau mỗi cửa sổ thời gian (mặc định 20 giây).
- `exp = cuối cửa sổ + QR_GRACE_SECONDS`.
- Thứ tự xác minh: định dạng → **HMAC (`hmac.compare_digest`)** → parse JSON → kiểu dữ liệu →
  thời hạn. Không tin trường nào trước khi chữ ký được xác minh.
- Mã lỗi: `MALFORMED`, `BAD_SIGNATURE`, `QR_EXPIRED`.

## 7. Biện pháp bảo mật đã áp dụng
- Chỉ dùng thư viện chuẩn (`hmac`, `hashlib`, `secrets`), không tự viết thuật toán mật mã.
- Khóa HMAC 32 byte sinh bằng CSPRNG, lưu trong `.env` (quyền 600, đã đưa vào `.gitignore`).
  App từ chối khởi động nếu thiếu khóa hoặc khóa ngắn hơn 32 byte.
- Mật khẩu băm bằng `werkzeug.security` (scrypt). Khi đăng nhập luôn chạy một lần kiểm tra hash,
  kể cả với tài khoản không tồn tại, để không lộ tài khoản nào có thật.
- CSRF cho mọi form POST; cookie phiên `HttpOnly` và `SameSite=Lax`; đăng xuất chỉ nhận POST.
- Chống open redirect ở tham số `next`; bỏ dữ liệu phiên cũ khi đăng nhập.
- Phân quyền theo vai trò; giảng viên chỉ thấy lớp của mình (lớp người khác trả 404).
- Bật kiểm tra khóa ngoại SQLite; giới hạn file tải lên 1 MB.

## 8. Hạn chế đã biết
HMAC không ngăn chuyển tiếp một QR hợp lệ giữa các sinh viên (test `test_tc15_forwarded_qr_is_accepted_but_logged`
chứng minh điều này). Biện pháp giảm thiểu: QR xoay vòng ngắn (mặc định 20 giây + 5 giây dung sai), bắt buộc
đăng nhập, ghi IP và User-Agent của từng lượt để giảng viên đối chiếu.

Lượt `BAD_SIGNATURE`/`MALFORMED` được ghi nhật ký nhưng không gắn với phiên nào, vì chưa xác minh được chữ ký
thì không tin `sid` trong QR. Nếu chạy sau reverse proxy, cần cấu hình `ProxyFix` để IP ghi nhận là IP thật của SV.
