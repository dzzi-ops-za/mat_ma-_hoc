# BÁO CÁO KỸ THUẬT
## Hệ thống điểm danh sinh viên bằng mã QR có xác thực HMAC-SHA256

---

## 1. Giới thiệu

### 1.1. Đặt vấn đề
Điểm danh bằng cách gọi tên tốn thời gian, còn điểm danh bằng QR tĩnh thì dễ bị lạm dụng: ai có
ảnh QR là điểm danh được, và ai cũng có thể tự tạo QR với nội dung tùy ý. Đề tài xây dựng một
hệ thống điểm danh bằng QR trong đó:

- QR chỉ do máy chủ tạo ra. Mọi QR bị sửa hoặc giả mạo đều bị phát hiện nhờ **HMAC-SHA256**.
- QR có thời hạn ngắn và gắn với một phiên điểm danh có trạng thái.
- Mỗi tài khoản chỉ điểm danh được một lần trong một phiên.

### 1.2. Mục tiêu
1. Website có hai vai trò: giảng viên (quản lý lớp, sinh viên, phiên điểm danh, xuất kết quả)
   và sinh viên (đăng nhập, quét QR, xem lịch sử).
2. QR chứa thông tin phiên kèm thẻ HMAC-SHA256; máy chủ xác minh trước khi ghi nhận.
3. Kiểm tra thời hạn và trạng thái phiên, chống điểm danh lặp.
4. Lưu và xuất kết quả; kiểm thử đầy đủ các trường hợp QR hợp lệ, bị sửa, hết hạn và điểm danh lặp.

### 1.3. Phạm vi
- Ứng dụng web chạy trên máy chủ Flask, truy cập bằng trình duyệt máy tính hoặc điện thoại.
- Không đặt mục tiêu chống tuyệt đối việc chuyển tiếp QR hợp lệ giữa các sinh viên. Đây là giới
  hạn vốn có của HMAC, được phân tích ở mục 6.3.

---

## 2. Cơ sở lý thuyết

### 2.1. Hàm băm SHA-256
SHA-256 (họ SHA-2, chuẩn FIPS 180-4) ánh xạ dữ liệu có độ dài bất kỳ thành giá trị 256 bit.
Hàm có các tính chất kháng tiền ảnh, kháng tiền ảnh thứ hai và kháng va chạm. Tuy nhiên chỉ băm
thôi thì **không xác thực được nguồn gốc**: kẻ tấn công sửa dữ liệu rồi tính lại giá trị băm là xong.

### 2.2. HMAC
HMAC (RFC 2104, FIPS 198-1) là mã xác thực thông điệp dựa trên hàm băm và một khóa bí mật `K`:

```
HMAC(K, m) = H( (K' ⊕ opad) ‖ H( (K' ⊕ ipad) ‖ m ) )
```

trong đó `K'` là khóa được đệm hoặc băm về đúng kích thước khối, còn `ipad = 0x36…` và
`opad = 0x5c…`. Các tính chất dùng trong đề tài:

- **Toàn vẹn:** sửa bất kỳ bit nào của `m` thì thẻ thay đổi hoàn toàn.
- **Xác thực nguồn gốc:** không có `K` thì không tạo được thẻ hợp lệ cho thông điệp mới, tức là
  không giả mạo được (tính chất EUF-CMA).
- Cấu trúc lồng hai lớp giúp HMAC-SHA256 không bị tấn công mở rộng độ dài (length extension),
  điều mà cách ghép đơn giản `H(K ‖ m)` mắc phải.

HMAC là cơ chế **khóa đối xứng**: chỉ máy chủ giữ `K`, vừa ký vừa xác minh. Điều này phù hợp vì
QR do chính máy chủ phát ra và cũng do chính máy chủ kiểm tra.

### 2.3. Tấn công dựa vào thời gian (timing attack)
Nếu so sánh thẻ bằng `==`, phép so sánh dừng ngay ở byte sai đầu tiên. Kẻ tấn công đo thời gian
phản hồi có thể đoán dần từng byte của thẻ. Vì vậy hệ thống dùng `hmac.compare_digest`, hàm so
sánh trong thời gian không phụ thuộc vào vị trí byte sai.

### 2.4. Tấn công phát lại (replay) và chuyển tiếp (relay)
- **Replay:** dùng lại một QR hợp lệ cũ. Hệ thống chặn bằng thời hạn ngắn (`exp`, cửa sổ `w`)
  và trạng thái phiên.
- **Relay:** chuyển một QR *đang hợp lệ* cho người khác ở xa. HMAC không chặn được, vì QR vẫn
  đúng chữ ký. Hệ thống chỉ giảm thiểu được (xem mục 6.3).

### 2.5. Thư viện sử dụng
Hệ thống **không tự cài đặt thuật toán mật mã**, mà chỉ dùng thư viện chuẩn của Python đã được kiểm chứng:

| Mục đích | Thư viện |
|---|---|
| HMAC-SHA256 | `hmac`, `hashlib` |
| Sinh khóa, nonce | `secrets` (lấy từ bộ sinh số ngẫu nhiên an toàn của hệ điều hành) |
| Băm mật khẩu | `werkzeug.security` (scrypt) |
| CSRF | Flask-WTF |

---

## 3. Phân tích yêu cầu

### 3.1. Tác nhân và chức năng

| Tác nhân | Chức năng |
|---|---|
| Giảng viên | Đăng nhập; thêm/sửa/xóa lớp; tạo tài khoản SV; thêm SV vào lớp (thủ công hoặc CSV); mở phiên (tiêu đề, thời lượng, chu kỳ đổi QR); chiếu QR; theo dõi số có mặt; đóng phiên; xem danh sách có mặt/vắng, nhật ký từ chối; xuất CSV/Excel theo phiên và theo lớp |
| Sinh viên | Đăng nhập; quét QR (camera điện thoại hoặc trang quét trên web); xác nhận điểm danh; xem lớp và lịch sử điểm danh |
| Máy chủ | Ký QR; xác minh HMAC, thời hạn, trạng thái phiên, thành viên lớp, chống lặp; ghi nhật ký |

### 3.2. Yêu cầu phi chức năng
- **Bảo mật:** khóa bí mật không nằm trong mã nguồn; mật khẩu được băm; CSRF; phân quyền theo
  vai trò và theo chủ sở hữu lớp.
- **Dễ cài đặt:** SQLite, không cần máy chủ CSDL riêng; cài đặt bằng `pip install`.
- **Kiểm thử được:** đồng hồ giả lập được, có bộ test tự động.

---

## 4. Thiết kế

### 4.1. Kiến trúc

```mermaid
flowchart LR
  subgraph Client
    GV[Trình duyệt giảng viên<br/>trang chiếu QR]
    SV[Điện thoại sinh viên<br/>camera / trang quét]
  end
  subgraph Server[Flask]
    AUTH[auth: đăng nhập, phân quyền]
    LEC[lecturer: lớp, SV, phiên, xuất file]
    STU[student + api: điểm danh]
    CRY[crypto/qr_token.py<br/>HMAC-SHA256]
    CHK[services/checkin.py<br/>chuỗi xác minh]
  end
  DB[(SQLite)]
  ENV[[.env: SECRET_KEY, QR_HMAC_KEY]]
  GV -- GET /qr mỗi chu kỳ --> LEC
  LEC --> CRY
  SV -- POST /api/checkin --> STU --> CHK --> CRY
  CHK --> DB
  LEC --> DB
  ENV -.-> CRY
```

Mã nguồn được chia theo lớp:
- **Route** (`auth`, `lecturer`, `student`, `api`): chỉ xử lý HTTP.
- **Nghiệp vụ** (`services/`): kiểm tra dữ liệu, xác minh điểm danh, xuất file.
- **Mật mã** (`crypto/`): không phụ thuộc Flask hay CSDL, nên kiểm thử độc lập được.

### 4.2. Cơ sở dữ liệu

```mermaid
erDiagram
  users ||--o{ classes : "giảng dạy"
  users ||--o{ enrollments : ""
  classes ||--o{ enrollments : ""
  classes ||--o{ attendance_sessions : ""
  attendance_sessions ||--o{ attendance_records : ""
  users ||--o{ attendance_records : ""
  users ||--o{ checkin_attempts : ""
  users { int id PK; string username UK; string password_hash; string role; string student_code UK }
  classes { int id PK; string code UK; string name; int lecturer_id FK }
  enrollments { int class_id PK; int student_id PK }
  attendance_sessions { string id PK "UUID"; int class_id FK; datetime starts_at; datetime expires_at; string status; int rotate_seconds }
  attendance_records { int id PK; string session_id FK; int student_id FK; datetime checked_at; string ip; string user_agent }
  checkin_attempts { int id PK; int user_id; string session_id; datetime at; string result; string reason; string ip }
```

Các ràng buộc quan trọng:
- `UNIQUE(session_id, student_id)` trên `attendance_records` chống điểm danh lặp ở tầng CSDL,
  đúng cả khi hai request đến cùng lúc.
- `CHECK` cho `role`, `status`, `rotate_seconds` và `expires_at > starts_at`; bật kiểm tra khóa
  ngoại của SQLite.
- Thời gian lưu theo UTC và đổi sang giờ Việt Nam khi hiển thị.

### 4.3. Định dạng token QR

```
token   = B64URL(payload_json) "." B64URL(HMAC_SHA256(K, B64URL(payload_json)))
payload = {"v":1, "sid":"<UUID phiên>", "cid":<id lớp>, "w":<số cửa sổ>, "exp":<unix>, "n":"<nonce>"}
QR      = https://<máy chủ>/student/checkin?t=<token>
```

| Trường | Ý nghĩa |
|---|---|
| `v` | Phiên bản định dạng, để có thể nâng cấp sau này |
| `sid`, `cid` | Phiên và lớp. Hai giá trị phải khớp nhau trong CSDL |
| `w` | `floor(now / rotate_seconds)`: QR tự đổi theo từng cửa sổ thời gian |
| `exp` | Cuối cửa sổ cộng dung sai (mặc định 5 giây) |
| `n` | Nonce 64 bit ngẫu nhiên, để hai QR không bao giờ trùng nhau |

Một số quyết định thiết kế:
- **HMAC được tính trên chính chuỗi base64 được truyền đi**, không tính trên JSON sau khi parse
  lại. Nhờ vậy không có sai lệch do cách serialize, và không phải parse dữ liệu chưa xác thực.
- **QR không chứa thông tin sinh viên.** Danh tính lấy từ phiên đăng nhập trên máy chủ.
- Khóa `K` dài 32 byte, sinh bằng `secrets.token_hex(32)`, lưu trong `.env` (quyền 600, nằm
  trong `.gitignore`). Ứng dụng từ chối khởi động nếu khóa ngắn hơn 32 byte.

### 4.4. Luồng mở phiên và chiếu QR

```mermaid
sequenceDiagram
  actor GV as Giảng viên
  participant B as Trình duyệt GV
  participant S as Máy chủ
  participant D as CSDL
  GV->>B: Mở phiên (tiêu đề, thời lượng, chu kỳ)
  B->>S: POST /lecturer/classes/{id}/sessions/new (+CSRF)
  S->>D: INSERT attendance_sessions (UUID, OPEN, expires_at)
  loop Mỗi chu kỳ (mặc định 20 giây)
    B->>S: GET /lecturer/sessions/{sid}/qr
    S->>S: kiểm tra phiên ACTIVE, tạo payload, ký HMAC
    S-->>B: {url, svg, refresh_in}
    B->>B: vẽ QR, đếm ngược
  end
  loop Mỗi 3 giây
    B->>S: GET /lecturer/sessions/{sid}/live
    S-->>B: số có mặt, danh sách, số lượt từ chối
  end
```

### 4.5. Luồng điểm danh và chuỗi xác minh

```mermaid
sequenceDiagram
  actor SV as Sinh viên
  participant P as Điện thoại
  participant S as Máy chủ
  participant D as CSDL
  SV->>P: Quét QR
  P->>S: GET /student/checkin?t=token
  alt chưa đăng nhập
    S-->>P: 302 /login?next=... (giữ nguyên token)
    P->>S: POST /login
  end
  S-->>P: Trang xác nhận (GET không ghi dữ liệu)
  SV->>P: Bấm "Điểm danh"
  P->>S: POST /student/checkin (token + CSRF + cookie phiên)
  S->>S: 1. Xác minh định dạng + HMAC (compare_digest)
  S->>D: 2. Tìm phiên theo sid, so cid
  S->>S: 3. Kiểm tra exp và cửa sổ w
  S->>S: 4. Phiên OPEN và starts_at ≤ now ≤ expires_at
  S->>D: 5. SV thuộc lớp?
  S->>D: 6. Đã điểm danh chưa? INSERT (UNIQUE)
  S->>D: Ghi checkin_attempts (mọi kết quả)
  S-->>P: Kết quả + mã lỗi
```

| Bước | Lỗi | HTTP |
|---|---|---|
| 1 | `MALFORMED`, `BAD_SIGNATURE` | 400 |
| 2 | `SESSION_NOT_FOUND`, `CLASS_MISMATCH` | 404, 400 |
| 3 | `QR_EXPIRED` | 410 |
| 4 | `SESSION_CLOSED`, `SESSION_NOT_STARTED`, `SESSION_EXPIRED` | 410, 409, 410 |
| 5 | `NOT_ENROLLED` | 403 |
| 6 | `DUPLICATE` | 409 |
| — | `OK` | 201 |

**Nguyên tắc: xác minh chữ ký trước khi đọc bất kỳ trường nào.** Khi chữ ký sai, nhật ký không
ghi `sid` của QR, vì giá trị đó chưa được xác thực.

---

## 5. Cài đặt

### 5.1. Công nghệ
Python 3.11+, Flask 3, Flask-SQLAlchemy, Flask-Login, Flask-WTF, SQLite, `qrcode` (sinh SVG ở
máy chủ), `openpyxl` (xuất Excel), Bootstrap 5, `html5-qrcode` (quét bằng camera trên web), pytest.

### 5.2. Các module chính

| File | Vai trò |
|---|---|
| `app/crypto/qr_token.py` | `issue_qr_token`, `verify_signature`, `check_freshness`, `verify_qr_token` |
| `app/services/checkin.py` | `process_checkin`: chuỗi 6 bước xác minh, ghi nhật ký |
| `app/lecturer/sessions.py` | Tạo, đóng phiên; API `/qr`, `/live`; xuất file |
| `app/services/export.py` | Bảng có mặt/vắng, ma trận tổng hợp, CSV (BOM UTF-8) và XLSX, chống formula injection |
| `app/services/students.py` | Kiểm tra dữ liệu lớp và SV, nhập CSV |
| `app/clock.py` | Nguồn thời gian duy nhất, giúp kiểm thử hết hạn mà không phải chờ |

### 5.3. Đoạn mã cốt lõi

```python
def sign_payload(key, payload):
    body = b64url_encode(canonical_json(payload))
    signature = hmac.new(key, body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{b64url_encode(signature)}"

def verify_signature(key, token):
    body, sig_text = split_and_check_format(token)          # MALFORMED
    expected = hmac.new(key, body.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(b64url_decode(sig_text), expected):
        raise BadSignature()                                 # BAD_SIGNATURE
    payload = json.loads(b64url_decode(body))                # chỉ parse sau khi chữ ký đúng
    _validate_payload_schema(payload)
    return payload
```

(Đã rút gọn; mã đầy đủ ở `app/crypto/qr_token.py`.)

---

## 6. Phân tích bảo mật

### 6.1. Mô hình mối đe dọa

| # | Mối đe dọa | Biện pháp | Kiểm chứng |
|---|---|---|---|
| T1 | Sửa nội dung QR (đổi phiên, lớp, thời hạn) | HMAC-SHA256 trên toàn bộ payload | TC02 |
| T2 | Tự tạo QR giả | Không có khóa `K` thì không tạo được thẻ đúng | TC03, TC04 |
| T3 | Đoán thẻ dần qua thời gian phản hồi | `hmac.compare_digest` | Xem lại mã |
| T4 | Dùng lại QR cũ (replay) | `exp`, cửa sổ `w`, QR xoay 20 giây | TC06 |
| T5 | Điểm danh sau khi phiên kết thúc | Kiểm tra `status` và `expires_at` | TC07, TC08 |
| T6 | Điểm danh nhiều lần | Kiểm tra trước + `UNIQUE` trong CSDL | TC09, TC10 |
| T7 | Điểm danh hộ bằng cách sửa MSSV trong QR | QR không chứa danh tính; danh tính lấy từ phiên đăng nhập | Thiết kế |
| T8 | SV lớp khác điểm danh | Kiểm tra `enrollments` | TC11 |
| T9 | Truy cập trái quyền (SV vào trang GV, GV xem lớp người khác) | `role_required`, kiểm tra chủ sở hữu (404) | TC13 |
| T10 | CSRF: trang độc hại gửi request thay SV | Flask-WTF CSRF, cookie `SameSite=Lax`; GET không ghi dữ liệu | TC14 |
| T11 | Lộ mật khẩu từ CSDL | Băm scrypt có salt | Test tạo SV |
| T12 | Dò tài khoản qua đăng nhập | Thông báo lỗi chung; luôn chạy kiểm tra hash | `test_bad_credentials_same_generic_error` |
| T13 | Chuyển hướng ra trang ngoài sau đăng nhập (open redirect) | Chỉ chấp nhận đường dẫn nội bộ | `test_open_redirect_blocked` |
| T14 | Formula injection khi GV mở file xuất | Thêm `'` trước ô bắt đầu bằng `= + - @` | TC17 |
| T15 | Lộ khóa trong mã nguồn | Khóa nằm trong `.env`, có `.gitignore`, kiểm tra độ dài khi khởi động | `test_app_refuses_to_start_without_hmac_key` |
| T16 | Chuyển tiếp QR hợp lệ (relay) | **Chỉ giảm thiểu**, xem 6.3 | TC15 |

### 6.2. Quản lý khóa
- Khóa được sinh bằng CSPRNG (`scripts/gen_env.py`) và lưu trong file có quyền 600.
- Đổi khóa (`--force`) làm toàn bộ QR đang lưu hành mất hiệu lực ngay. Vì QR chỉ sống khoảng
  25 giây nên việc này gần như không ảnh hưởng người dùng.
- Hướng mở rộng: dẫn xuất khóa con cho từng phiên bằng HKDF, `K_sid = HKDF(K, info = sid)`,
  để giới hạn phạm vi ảnh hưởng nếu một khóa bị lộ.

### 6.3. Hạn chế: chuyển tiếp QR
HMAC chỉ chứng minh QR **do máy chủ tạo ra và chưa bị sửa**. Nó không chứng minh **người gửi
đang có mặt trong lớp**. Nếu SV A chụp QR và gửi ngay cho SV B ở nhà, B vẫn điểm danh được khi
QR còn hạn. Test TC15 chứng minh điều này.

Các biện pháp giảm thiểu đã cài đặt:
1. QR xoay vòng ngắn (10–120 giây, mặc định 20 giây + 5 giây dung sai), nên ảnh chụp nhanh mất hiệu lực.
2. Bắt buộc đăng nhập, nên B phải tự đăng nhập bằng tài khoản của mình.
3. Ghi IP và User-Agent của từng lượt. Giảng viên có thể phát hiện IP ngoài mạng trường, hoặc
   nhiều tài khoản cùng một thiết bị.

Các biện pháp có thể bổ sung (mỗi cái có giới hạn riêng):
- Giới hạn dải IP Wi-Fi của lớp. Có thể bị vượt qua bằng VPN hoặc proxy.
- Kiểm tra vị trí GPS. Có thể bị giả mạo.
- Ràng buộc thiết bị cho từng tài khoản. Bất tiện khi SV đổi máy.
- Giảng viên gọi tên ngẫu nhiên vài SV để đối chiếu. Đây là biện pháp ngoài kỹ thuật nhưng hiệu quả.

### 6.4. Các điểm cần lưu ý khi triển khai thật
- Chạy qua HTTPS và đặt `SESSION_COOKIE_SECURE=1`.
- Nếu đặt sau reverse proxy, cấu hình `ProxyFix` để ghi đúng IP.
- Thêm giới hạn số lần đăng nhập và số request điểm danh (rate limit), ví dụ bằng Flask-Limiter.
- Tải Bootstrap và `html5-qrcode` về phục vụ cục bộ, hoặc thêm thuộc tính SRI, để không phụ thuộc CDN.

---

## 7. Kiểm thử

- **Bộ kiểm thử tự động:** 103 ca, chia thành 6 file (`test_qr_token`, `test_auth`, `test_lecturer`,
  `test_sessions`, `test_checkin`, `test_export`), **103/103 đạt**.
- **Kịch bản và cách kiểm thử:** xem [KICH_BAN_KIEM_THU.md](KICH_BAN_KIEM_THU.md).
- **Kết quả chi tiết theo từng kịch bản TC01–TC17:** xem [KET_QUA_KIEM_THU.md](KET_QUA_KIEM_THU.md),
  sinh bằng lệnh `python -m scripts.test_report`.

Các kịch bản bắt buộc của đề bài:

| Yêu cầu | Kịch bản | Kết quả |
|---|---|---|
| QR hợp lệ | TC01 | Chấp nhận (201) |
| QR bị sửa | TC02, TC03, TC04 | Từ chối `BAD_SIGNATURE` |
| QR hết hạn | TC06, TC07, TC08 | Từ chối `QR_EXPIRED` / `SESSION_CLOSED` / `SESSION_EXPIRED` |
| Điểm danh lặp | TC09, TC10 | Từ chối `DUPLICATE`, CSDL chỉ có 1 bản ghi |

Ngoài ra đã chạy thử trên máy chủ thật bằng trình duyệt và curl: QR hợp lệ → 201, gửi lại → 409,
sửa `cid` → 400 `BAD_SIGNATURE`, thiếu CSRF → 400, QR quá hạn 3 giây → 410.

---

## 8. Kết luận và hướng phát triển

**Đã đạt được:**
- Website điểm danh có hai vai trò.
- QR được ký bằng HMAC-SHA256 và xoay vòng theo thời gian.
- Máy chủ xác minh theo một chuỗi 6 bước có thứ tự rõ ràng.
- Điểm danh lặp bị chặn ở cả tầng mã lẫn tầng CSDL.
- Có nhật ký đầy đủ, xuất CSV/Excel, và bộ kiểm thử tự động bao phủ các kịch bản yêu cầu.

**Hướng phát triển:**
- Dẫn xuất khóa theo phiên bằng HKDF; hỗ trợ xoay khóa có lịch.
- Thêm rate limiting và khóa tài khoản tạm thời khi đăng nhập sai nhiều lần.
- Thêm tùy chọn giới hạn IP hoặc vị trí cho từng lớp; cảnh báo khi một thiết bị điểm danh cho
  nhiều tài khoản.
- Đóng gói Docker; chuyển sang PostgreSQL khi số người dùng lớn.

## Tài liệu tham khảo
1. H. Krawczyk, M. Bellare, R. Canetti, *RFC 2104 – HMAC: Keyed-Hashing for Message Authentication*, 1997.
2. NIST, *FIPS 198-1 – The Keyed-Hash Message Authentication Code (HMAC)*, 2008.
3. NIST, *FIPS 180-4 – Secure Hash Standard (SHS)*, 2015.
4. Python Software Foundation, tài liệu module `hmac`, `hashlib`, `secrets`.
5. OWASP, *Cross-Site Request Forgery Prevention Cheat Sheet*; *CSV Injection*.
