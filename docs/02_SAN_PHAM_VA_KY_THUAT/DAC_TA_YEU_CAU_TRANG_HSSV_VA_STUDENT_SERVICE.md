# ĐẶC TẢ YÊU CẦU & KẾ HOẠCH TRIỂN KHAI CỔNG HỌC SINH / SINH VIÊN (STUDENT PORTAL) & `student-service`

- **Phiên bản:** 1.0
- **Ngày lập:** 2026-12-11
- **Phạm vi:** Hệ sinh thái QuizGen AI (Auth Flow, Lecturer Study Groups, Student Portal, Student AI, Support, Admin Verification, `student-service`)
- **Nguyên tắc cốt lõi:**
  1. **100% Miễn phí (Free) cho Học sinh / Sinh viên:** Không bán gói, không paywall, không trừ token cá nhân.
  2. **Tách biệt Microservice (`student-service` — port `8009`):** Độc lập nghiệp vụ học tập/lớp ôn tập/bài thi thử, giao tiếp qua `api-gateway` (`/api/v1/student/*`), tuân thủ Docker non-root (`USER appuser`) và PostgreSQL/Redis chuẩn hệ thống.
  3. **An toàn & Chống lạm dụng AI:** AI riêng cho HS/SV (`Quanta Student AI`) chỉ hỗ trợ **Hỏi – Đáp & Viết/Minh họa giải thích trên giao diện**, tuyệt đối không có công cụ can thiệp hệ thống, tạo đề hàng loạt hay thay đổi dữ liệu.

---

## 1. Kiến trúc Tổng thể & Vai trò Người dùng

| Vai trò (`role`) | Cổng truy cập | Trạng thái kích hoạt sau ĐK | Chi phí | Quyền hạn chính |
| :--- | :--- | :--- | :--- | :--- |
| `student` (Học sinh / Sinh viên) | Student Portal | Kích hoạt ngay sau khi xác thực Email OTP | **100% Free** | Tham gia nhóm học tập, làm bài ôn tập/thi thử, xem điểm & câu sai, hỏi Quanta Student AI, gửi phiếu Support |
| `lecturer` (Giảng viên) | Lecturer Workspace | **`pending_approval`** — Chờ Admin duyệt minh chứng | Theo gói (Free/Pro/Enterprise) | Tạo & quản lý nhóm học tập, giao đề thi/ôn tập hẹn giờ tự mở, xem thống kê điểm/câu sai của lớp |
| `head_of_department` | Lecturer + Bộ môn | Được Admin nâng quyền | Theo gói | Như Giảng viên + duyệt đề bộ môn |
| `admin` | Admin Portal | Tài khoản quản trị | Nội bộ | Duyệt/từ chối hồ sơ minh chứng Giảng viên, quản lý toàn hệ thống |

### Sơ đồ kết nối Microservice mới
- **Service mới:** `services/student-service` (`quizgen-student-service`, port `8009`).
- **Gateway routing (`api-gateway`):** `/api/v1/student/{path:path}` → `http://student-service:8009/student/{path}`.
- **Database:** Dùng chung cụm PostgreSQL (`quizgen_db`) với các bảng riêng tiền tố `student_*` / `study_group_*` (hoặc SQLite fallback `data/student.db` khi dev local) + Redis (`quizgen-redis`) để lưu phiên làm bài tạm (auto-save) và rate-limit cho Quanta Student AI.

---

## 2. Luồng Xác thực, Đăng ký & Duyệt Minh chứng (Auth Flow A–Z)

### 2.1. Luồng Đăng ký Tài khoản mới (`RegisterScreen.tsx` + `auth-service`)
1. **Bước 1 — Nhập thông tin cơ bản & Lấy OTP:**
   - Người dùng nhập: Họ và tên, Email, Mật khẩu, Xác nhận mật khẩu.
   - Nút hành động chính phía dưới form là **"Lấy mã OTP"** (chưa cho chọn vai trò hoặc hoàn tất trước khi xác thực email).
   - Hệ thống gửi mã OTP 6 chữ số về Email (hiệu lực 5 phút, chống spam gửi lại 60s).
2. **Bước 2 — Nhập mã OTP & Chọn Vai trò:**
   - Sau khi nhập đúng OTP, giao diện hiển thị **2 lựa chọn vai trò rõ ràng**:
     - **Option A: Đăng ký với vai trò Học sinh / Sinh viên (`student`)**
       - Tài khoản mặc định gắn `role = "student"`, `verification_status = "approved"`, `status = "active"`.
       - Tùy chọn điền nhanh: Trường / Lớp / Mã SV (có thể bỏ qua và cập nhật sau).
       - Bấm **"Hoàn tất Đăng ký"** → tự động kích hoạt và cho phép đăng nhập ngay vào **Student Portal**.
     - **Option B: Đăng ký với vai trò Giảng viên (`lecturer`)**
       - Khi chọn Option B, giao diện mở rộng thêm **Hộp Nộp Minh Chứng Giảng Viên** (bắt buộc):
         - Trường Đại học / Cao đẳng / THPT đang công tác.
         - Khoa / Bộ môn, Học hàm / Học vị.
         - Email công vụ (nếu có) hoặc Mã cán bộ/giảng viên.
         - **Tệp minh chứng (bắt buộc ít nhất 1 file PNG/JPG/PDF ≤ 5MB):** Thẻ giảng viên, Quyết định phân công giảng dạy, Hợp đồng lao động, hoặc ảnh trang hồ sơ giảng viên của trường.
       - Bấm **"Gửi hồ sơ & Đăng ký"**:
         - Tạo user trong `auth.db`/PostgreSQL với `role = "lecturer"`, `status = "pending_approval"` (hoặc `verification_status = "pending"`).
         - Hiển thị màn hình thông báo: *"Hồ sơ minh chứng Giảng viên đã được gửi. Vui lòng chờ Ban Quản Trị xét duyệt trước khi đăng nhập."*
3. **Bước 3 — Luồng Admin Duyệt Minh Chứng Giảng Viên (`AdminPortalScreen` + `admin-service`):**
   - Trong Admin Portal (`Người dùng & An ninh`), thêm tab/bộ lọc **"Chờ duyệt minh chứng"** kèm badge số lượng hồ sơ mới.
   - Admin xem chi tiết hồ sơ + **xem trực tiếp ảnh/PDF minh chứng** ngay trong modal.
   - **Nếu Phê duyệt:** chuyển `status = "active"`, `verification_status = "approved"`, gửi email thông báo tài khoản Giảng viên đã được kích hoạt.
   - **Nếu Từ chối:** Admin nhập lý do từ chối, chuyển `verification_status = "rejected"`, gửi email thông báo lý do (và cấp link/token để người dùng nộp bổ sung minh chứng nếu muốn, tránh kẹt email).
4. **Bước 4 — Luồng Đăng nhập (`LoginScreen.tsx` + `auth-service`):**
   - Nếu tài khoản có `status === "pending_approval"` → chặn đăng nhập và báo rõ: *"Tài khoản Giảng viên của bạn đang chờ Admin duyệt minh chứng."*
   - Nếu `status === "rejected"` → báo lý do từ chối và cho phép mở form nộp lại minh chứng.
   - Nếu `status === "active"`:
     - `role === "student"` → điều hướng thẳng vào **Student Portal**.
     - `role === "lecturer"` / `head_of_department` → điều hướng vào **Lecturer Workspace**.
     - `role === "admin"` → quy trình 2FA vào **Admin Portal**.
   - **Đăng nhập Google OAuth:** Nếu là email mới chưa có trong hệ thống, chuyển qua bước chọn 2 vai trò tương tự Bước 2 (HS/SV vào ngay; Giảng viên nộp minh chứng chờ duyệt).

---

## 3. Đặc tả Cổng Học sinh / Sinh viên (Student Portal)

> **Nguyên tắc:** Giao diện gọn nhẹ, không có tab Giá cả/Gói cước/Mua Token, không có nút tạo đề/trộn mã đề, kế thừa **Theme 4 mùa & Logo Web/Quanta** từ `ThemeContext`.

### 3.1. Cấu trúc các màn hình chính của HS/SV
1. **Tổng quan Học tập (`StudentOverviewTab`):**
   - Thống kê nhanh: Số nhóm đang tham gia, Số bài đang mở (`Đang diễn ra`), Số bài sắp mở, Tổng bài đã hoàn thành, Điểm trung bình.
   - Danh sách **Bài tập / Thi thử cần làm ngay** (sắp xếp ưu tiên bài sắp hết hạn).
   - Lịch mở bài sắp tới (đếm ngược thời gian thực tới `open_at`).
2. **Nhóm Học tập (`StudentGroupsTab`):**
   - **Cách HS/SV tham gia (Join) vào nhóm của Giảng viên:**
     - **Cách 1 (Phổ biến nhất):** Nhập **Mã nhóm (6–8 ký tự, VD: `CS101-A9`)** vào ô "Tham gia nhóm".
     - **Cách 2:** Nhấn trực tiếp **Link mời** do Giảng viên gửi (VD: `https://.../join-group/CS101-A9`) hoặc **Quét mã QR** — nếu chưa đăng nhập sẽ nhớ mã nhóm, sau khi đăng nhập/đăng ký HS/SV xong tự động join nhóm.
     - **Cách 3:** Tìm kiếm trong danh sách nhóm **Công khai** theo Tên nhóm / Tên Giảng viên / Môn học (nếu Giảng viên bật chế độ cho phép tìm kiếm).
   - **Trạng thái tham gia:**
     - Nhóm mở (`auto_approve`): Vào thẳng nhóm ngay lập tức.
     - Nhóm cần duyệt (`approval_required`): Gửi yêu cầu kèm lời nhắn/MSSV, hiện trạng thái *"Đang chờ Giảng viên duyệt"*.
   - **Bên trong 1 Nhóm học tập:**
     - Thông báo & tài liệu ghim từ Giảng viên.
     - Danh sách bài Ôn tập / Thi thử trong nhóm chia rõ 3 trạng thái:
       - `Sắp mở` (hiện đồng hồ đếm ngược tới giờ `open_at`, khóa nút Làm bài).
       - `Đang mở` (hiện hạn chót `close_at`, nút **"Bắt đầu làm bài"** hoặc **"Làm tiếp"**).
       - `Đã đóng / Đã hoàn thành` (nút **"Xem điểm & Câu sai"** nếu Giảng viên cho phép).
3. **Phòng Làm bài Ôn tập & Thi thử (`StudentExamRunner`):**
   - **2 Chế độ làm bài:**
     - **Ôn tập (Practice Mode):** Không giới hạn hoặc giới hạn nhẹ thời gian, có nút kiểm tra từng câu hoặc nộp toàn bài, cho phép làm lại nhiều lần (`max_attempts = 0` nghĩa là không giới hạn) để ghi nhớ kiến thức.
     - **Thi thử (Mock Exam Mode):** Đếm ngược thời gian (`duration_minutes`), thanh điều hướng câu hỏi (đã làm / chưa làm / đánh dấu xem lại), **tự động lưu đáp án mỗi 5 giây / mỗi lần chọn** lên Redis + `localStorage` chống mất bài khi F5 hoặc rớt mạng, tự động nộp bài khi hết giờ.
   - **Màn hình Kết quả & Xem lại Câu sai (`StudentResultReview`):**
     - Hiển thị ngay Điểm số (thang 10), Số câu đúng/sai/bỏ trống, Thời gian hoàn thành.
     - **Bộ lọc xem lại cực nhanh:** `Tất cả câu` | `Chỉ câu làm sai` | `Câu làm đúng`.
     - Mỗi câu sai tô đỏ đáp án HS/SV đã chọn, tô xanh đáp án đúng, kèm **Lời giải thích chi tiết** (nếu Giảng viên bật tùy chọn hiển thị lời giải).
     - Nút **"Hỏi Quanta câu này"** ngay dưới mỗi câu sai → mở ngay Quanta Student AI kèm ngữ cảnh câu hỏi đó để AI giải thích cặn kẽ vì sao đáp án kia đúng!
4. **Lịch sử & Kho Câu sai Cá nhân (`StudentHistoryTab`):**
   - Xem lại lịch sử tất cả các lần làm bài theo môn/nhóm.
   - Tổng hợp các câu từng làm sai để HS/SV ôn tập lại trước kỳ thi thật.
5. **Hỗ trợ Kỹ thuật (`StudentSupportTab`):**
   - Dùng chung hạ tầng `support-service` (port `8008`):
   - HS/SV tạo phiếu hỗ trợ (chọn danh mục: *Lỗi vào nhóm*, *Lỗi làm bài/tính điểm*, *Lỗi tài khoản*, *Khác*), theo dõi phản hồi từ Admin và trao đổi trực tiếp trong luồng ticket.

---

## 4. Đặc tả Trợ lý AI riêng cho HS/SV (`Quanta Student AI`)

1. **Giới hạn nghiệp vụ tuyệt đối (Read-Only + Hỏi đáp học thuật):**
   - **Chỉ hỏi đáp & giảng bài:** Giải thích khái niệm, phân tích câu hỏi trắc nghiệm/tự luận, gợi ý phương pháp làm bài (theo phong cách sư phạm, không chỉ đưa đáp án suông khi HS/SV đang ôn tập).
   - **KHÔNG có các tính năng can thiệp:** Không gọi API tạo đề, không chỉnh sửa dữ liệu, không xuất file OMR, không điều hướng thao tác quản trị, không truy cập dữ liệu của Giảng viên/Admin hay đáp án ẩn khi bài thi thử đang khóa đáp án.
2. **Cánh tay viết hỗ trợ (Visual Teaching Pointer / Writing Aid):**
   - Cho phép Quanta Student AI phát các hành động nhẹ trên giao diện học tập của HS/SV:
     - `highlight_question`: Cuộn tới và đánh dấu khung câu hỏi HS/SV đang thắc mắc khi xem lại bài.
     - `write_step_hint`: Gõ/trình bày từng bước giải thích (hỗ trợ KaTeX công thức Toán/Lý/Hóa) vào thẻ ghi chú/bảng nháp bên cạnh câu hỏi để HS/SV dễ theo dõi trực quan.
3. **Miễn phí & Chống lạm dụng:**
   - 100% Free cho HS/SV, không hiện màn hình mua gói/nâng cấp.
   - Áp dụng Rate-limit ở `student-service` + Redis (VD: tối đa 20 câu hỏi/giờ hoặc 60 câu/ngày/tài khoản) để bảo vệ quota API chung của hệ thống.

---

## 5. Luồng Giảng viên Tạo & Quản lý Nhóm Học tập / Thi thử

Để tối ưu hiệu quả giảng dạy và quản trị lớp đông sinh viên, luồng bên phía Giảng viên (`Lecturer Workspace`) cần có các cơ chế sau:

### 5.1. Tạo & Cấu hình Nhóm Học tập
- Vị trí: Mục mới **"Lớp & Nhóm Học tập"** trong giao diện Giảng viên (tách biệt với `Q-Group` chat đồng nghiệp để không lẫn lộn giữa chat nội bộ giảng viên và lớp học của sinh viên).
- Thông tin tạo nhóm:
  - Tên nhóm (VD: `Cấu trúc Dữ liệu & Giải thuật - Lớp K24A`).
  - Môn học / Học phần, Học kỳ (`HK1 2026-2027`).
  - Mô tả & Thông báo ghim đầu lớp.
  - **Cơ chế tham gia:** `Tự động vào bằng Mã` | `Xin vào chờ Giảng viên duyệt` | `Khóa tuyển sinh viên mới`.
  - **Mã mời tự động:** Mã ngắn 6–8 ký tự + Link mời 1 chạm + Mã QR hiển thị ngay trên thẻ nhóm (có nút **Copy Link / Copy Mã** và **Đổi mã mới**).

### 5.2. Cách Giảng viên Quản lý & Sắp xếp các Nhóm (Logic & Hiệu quả)
1. **Ghim nhóm ưu tiên (`Pin`):** Nhóm đang dạy chính trong tuần được ghim lên đầu danh sách.
2. **Phân nhóm theo Học kỳ & Trạng thái (`Active` / `Archived`):**
   - Cuối kỳ, Giảng viên bấm **"Lưu trữ (Archive)"** để cất các lớp cũ (vẫn giữ nguyên bảng điểm & lịch sử bài làm để tra cứu, nhưng không làm rối màn hình chính).
3. **Tìm kiếm & Sắp xếp đa chiều:**
   - Tìm nhanh theo Tên nhóm, Mã nhóm, Môn học.
   - Sắp xếp theo: `Ghim & Cập nhật mới nhất` | `Tên A–Z` | `Số lượng HS/SV` | `Có bài đang mở / Chờ duyệt thành viên`.
   - Badge thông báo đỏ ngay trên thẻ nhóm khi có HS/SV mới xin vào nhóm cần duyệt.
4. **Quản lý Thành viên trong nhóm:**
   - Tab `Thành viên`: Duyệt hàng loạt (1 nút **"Duyệt tất cả"**), Từ chối, Xóa khỏi nhóm, Tìm theo tên/email/MSSV.

### 5.3. Giao bài Ôn tập / Thi thử & Hẹn giờ Tự mở
1. Giảng viên chọn **1 đề thi/bộ câu hỏi** từ Ngân hàng đề của mình (`exam-service`) → bấm **"Giao cho Nhóm học tập"** (có thể chọn giao 1 lúc cho nhiều nhóm cùng lúc!).
2. **Cấu hình thông minh:**
   - **Chế độ:** `Ôn tập (Practice)` hoặc `Thi thử (Mock Exam)`.
   - **Hẹn giờ tự mở (`open_at`) & tự đóng (`close_at`):** Lưu chuẩn UTC, hiển thị & nhập theo giờ Việt Nam (`UTC+7`). Đến đúng `open_at`, backend `student-service` tự mở quyền làm bài cho HS/SV mà Giảng viên không cần thao tác thêm.
   - **Thời lượng làm bài (`duration_minutes`)** & **Số lần làm tối đa (`max_attempts`)**.
   - **Trộn đề:** Bật/tắt trộn thứ tự câu hỏi và trộn thứ tự đáp án A/B/C/D cho mỗi lượt làm bài.
   - **Chính sách công bố Điểm & Xem lại câu sai:**
     - `after_submit`: Nộp xong hiện điểm + xem lại câu sai & lời giải ngay.
     - `after_close`: Nộp xong chỉ thấy thông báo đã nộp (hoặc chỉ thấy điểm), đến khi qua giờ `close_at` toàn lớp mới xem được đáp án đúng & câu sai (chống lộ đề khi lớp chưa làm xong!).
     - `score_only`: Chỉ hiện điểm số, ẩn đáp án chi tiết.
3. **Thống kê kết quả cho Giảng viên:**
   - Xem danh sách HS/SV đã nộp / chưa làm / đang làm, điểm trung bình, điểm cao nhất/thấp nhất, phổ điểm.
   - **Phân tích câu sai nhiều nhất (Top Wrong Questions):** Thống kê tỷ lệ làm sai theo từng câu để Giảng viên tập trung giảng lại trên lớp.
   - Xuất bảng điểm ra file CSV/PDF.

---

## 6. Đặc tả Kỹ thuật `student-service` (Port `8009`)

### 6.1. Cấu trúc thư mục chuẩn
```text
services/student-service/
├── Dockerfile               # Python 3.11-slim, non-root USER appuser, HEALTHCHECK
├── requirements.lock        # Pin version + --require-hashes đồng bộ chuẩn bảo mật
└── src/
    ├── main.py              # FastAPI app, CORS, /health
    ├── database.py          # PostgreSQL + SQLite fallback (/app/data/student.db)
    ├── auth.py              # Xác thực JWT / X-User-Role (student, lecturer, admin)
    ├── models.py            # SQLAlchemy ORM models
    └── routers/
        ├── groups.py        # CRUD nhóm học tập, mã mời, duyệt thành viên
        ├── assignments.py   # Giao bài từ exam-service, hẹn giờ open_at/close_at
        ├── attempts.py      # Bắt đầu làm bài, auto-save, chấm điểm, xem lại câu sai
        └── student_ai.py    # Quanta Student AI (chỉ hỏi đáp + visual hint, rate-limit)
```

### 6.2. Thiết kế Bảng Dữ liệu Cốt lõi (`PostgreSQL` / `student.db`)
1. `study_groups`: `id`, `lecturer_id`, `lecturer_email`, `lecturer_name`, `name`, `subject`, `semester`, `description`, `join_code` (unique), `join_policy` (`auto` | `approval` | `closed`), `is_public`, `is_pinned`, `is_archived`, `created_at`, `updated_at`.
2. `study_group_members`: `id`, `group_id`, `student_id`, `student_email`, `student_name`, `student_code`, `status` (`pending` | `approved` | `rejected` | `removed`), `joined_at`.
3. `study_group_announcements`: `id`, `group_id`, `author_email`, `title`, `content`, `attachment_url`, `is_pinned`, `created_at`.
4. `study_assignments`: `id`, `group_id`, `lecturer_email`, `exam_id`, `title`, `mode` (`practice` | `mock_exam`), `questions_snapshot_json` (snapshot đề tại thời điểm giao để tránh sửa đề làm lệch bài đã nộp), `open_at`, `close_at`, `duration_minutes`, `max_attempts`, `shuffle_questions`, `shuffle_options`, `result_policy` (`after_submit` | `after_close` | `score_only`), `allow_ai_hint`, `created_at`.
5. `student_attempts`: `id`, `assignment_id`, `group_id`, `student_id`, `student_email`, `student_name`, `attempt_number`, `status` (`in_progress` | `submitted` | `auto_submitted`), `answers_json`, `question_order_json`, `score`, `correct_count`, `total_questions`, `started_at`, `submitted_at`, `duration_seconds`.
6. `student_ai_messages`: `id`, `student_email`, `session_id`, `assignment_id` (nullable), `question_id` (nullable), `role`, `content`, `visual_aid_json`, `created_at`.
7. *(Mở rộng bảng `users` ở `auth-service` / `admin-service`)*: thêm `verification_status` (`approved` | `pending` | `rejected`), `proof_file_url`, `proof_note`, `reviewed_by`, `reviewed_at`, `reject_reason`.

### 6.3. Danh sách API chính của `student-service` (Prefix `/student`)
- **Nhóm học tập (Lecturer):**
  - `POST /student/groups` — Tạo nhóm mới (tự sinh `join_code`).
  - `GET /student/groups/lecturer` — Lấy danh sách nhóm của Giảng viên (hỗ trợ filter `archived`, `subject`, `search`, `sort`).
  - `PUT /student/groups/{group_id}` — Sửa thông tin, ghim/bỏ ghim, lưu trữ/khôi phục, đổi mã nhóm.
  - `GET /student/groups/{group_id}/members` — Danh sách thành viên & yêu cầu chờ duyệt.
  - `POST /student/groups/{group_id}/members/{member_id}/action` — `approve` | `reject` | `remove` | `approve_all`.
- **Nhóm học tập (Student):**
  - `POST /student/groups/join` — Tham gia bằng `join_code`.
  - `GET /student/groups/my` — Danh sách nhóm HS/SV đã tham gia hoặc đang chờ duyệt.
  - `GET /student/groups/public` — Tìm nhóm công khai.
- **Giao bài & Làm bài:**
  - `POST /student/assignments` — Giảng viên giao đề từ `exam-service` vào 1 hoặc nhiều nhóm (kèm `open_at`, `close_at`, `result_policy`).
  - `GET /student/groups/{group_id}/assignments` — Danh sách bài trong nhóm (tự tính trạng thái `upcoming` / `open` / `closed` theo UTC+7).
  - `POST /student/assignments/{assignment_id}/start` — HS/SV bắt đầu lượt làm mới (kiểm tra `open_at <= now <= close_at` & `max_attempts`, trả đề đã trộn nhưng **ẩn đáp án đúng** khi `in_progress`).
  - `PUT /student/attempts/{attempt_id}/save` — Lưu nháp đáp án đang chọn.
  - `POST /student/attempts/{attempt_id}/submit` — Chấm điểm phía server, lưu kết quả, trả điểm & danh sách câu sai (theo `result_policy`).
  - `GET /student/attempts/{attempt_id}/review` — Xem lại bài làm & lọc câu sai (chỉ mở đáp án khi thỏa `result_policy`).
  - `GET /student/assignments/{assignment_id}/analytics` — Bảng điểm & thống kê câu sai nhiều nhất cho Giảng viên.
- **Quanta Student AI:**
  - `POST /student/ai/chat` — Hỏi đáp học tập (rate-limited, read-only, trả markdown + tùy chọn `visual_aid` trỏ/viết hỗ trợ).
  - `GET /student/ai/history` & `DELETE /student/ai/history`.

---

## 7. Kế hoạch Triển khai theo Từng Giai đoạn (Roadmap 5 Phase)

| Giai đoạn | Nội dung công việc chính | Thành phần liên quan |
| :--- | :--- | :--- |
| **Phase 1: Auth & Duyệt Minh chứng GV** | Cập nhật luồng OTP → chọn 2 vai trò (`student` / `lecturer`), hộp nộp minh chứng GV, trạng thái `pending_approval`, màn hình Admin duyệt minh chứng + gửi mail kết quả | `auth-service`, `admin-service`, `RegisterScreen.tsx`, `LoginScreen.tsx`, `AdminPortalScreen.tsx` |
| **Phase 2: Khởi tạo `student-service` & Gateway** | Tạo microservice `services/student-service` (port `8009`, `Dockerfile` non-root, `requirements.lock`, PostgreSQL schema), khai báo `docker-compose.yml` và proxy `/api/v1/student/*` ở `api-gateway` | `services/student-service/`, `api-gateway/`, `docker-compose.yml` |
| **Phase 3: Luồng Giảng viên Nhóm Học tập** | Xây dựng UI Giảng viên tạo/ghim/lưu trữ/sắp xếp nhóm, quản lý mã mời/QR, duyệt HS/SV, giao đề từ Ngân hàng đề với lịch tự mở `open_at`/`close_at` và bảng thống kê câu sai | `src/components/lecturer/study-groups/*`, `student-service` |
| **Phase 4: Cổng Học sinh / Sinh viên** | Xây dựng `StudentPortalScreen.tsx` (Tổng quan, Nhóm học tập, Join bằng mã/link, Phòng thi thử/ôn tập có auto-save, Xem lại câu sai, Lịch sử, Support tích hợp) + đăng ký đầy đủ `quantaUIAddressMap.json` | `src/components/student/*`, `App.tsx`, `quantaUIAddressMap.json` |
| **Phase 5: Quanta Student AI & Kiểm thử E2E** | Xây dựng chatbot `Quanta Student AI` (chỉ hỏi đáp + cánh tay viết hỗ trợ, rate-limit Redis), viết unit test backend/frontend, chạy `check:ui-map`, `tsc --noEmit`, kiểm thử bảo mật (chặn HS/SV gọi API Giảng viên/Admin, chặn lộ đáp án trước giờ đóng đề) | `student_ai.py`, `src/components/student/StudentCopilot.tsx`, `tests/` |
