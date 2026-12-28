# Moodle 4.5 Demo Environment (UTH Courses Simulation)

Thư mục độc lập dựng **Moodle 4.5 LTS** (`erseco/alpine-moodle:4.5` + `mariadb:10.11.11`) kèm sẵn plugin `local_quizgen_bridge` được đóng gói trực tiếp trong `Dockerfile`, mô phỏng giao diện và luồng lấy Token thực tế của `courses.ut.edu.vn`.

## Cách chạy trên máy bất kỳ (3 bước)

1. Tạo file `.env` từ mẫu (đặt `MOODLE_PASSWORD` và `MOODLE_LECTURER_PASSWORD` mạnh; nếu chạy sau Cloudflare Tunnel HTTPS, đặt `WWWROOT=https://moodle-demo.hoanhvu.id.vn`):
   ```bash
   cd moodle-demo
   cp .env.example .env
   ```
2. Build & khởi chạy container (cổng mặc định `8088`, không đụng `3000` hay `8000–8008`):
   ```bash
   docker compose up -d --build
   ```
3. Đợi Moodle cài đặt xong lần đầu (~1–2 phút), chạy script khởi tạo idempotent:
   ```bash
   sh scripts/init-moodle.sh
   ```
   Script sẽ tự động:
   - Cấu hình `$CFG->reverseproxy = false; $CFG->sslproxy = true;` khi `WWWROOT` bắt đầu bằng `https://` (hoặc `reverseproxy = true` khi chạy local `http://localhost:...`).
   - Chạy `upgrade.php` để đăng ký/cập nhật plugin `local_quizgen_bridge`.
   - Bật REST Web Services, tạo 3 môn mẫu (`UTH-WEB`, `UTH-AI`, `UTH-CTDL`), tạo tài khoản giảng viên `giangvien` (`giangvien@ut.edu.vn`) và cấp quyền tự xem/tạo token.
   - Kích hoạt gói ngôn ngữ tiếng Việt (`vi`, tự fallback `en` nếu container offline), bật `forcelogin`, và áp giao diện thương hiệu UTH Courses (`#018486` / `#1EA69A`).

## Đăng nhập & Tự lấy Web Service Token trên giao diện web

1. Mở `WWWROOT` (`http://localhost:8088` hoặc `https://moodle-demo.hoanhvu.id.vn`).
2. Đăng nhập bằng tài khoản **Giảng viên**:
   - Tên đăng nhập: `giangvien` (`giangvien@ut.edu.vn`)
   - Mật khẩu: giá trị `MOODLE_LECTURER_PASSWORD` trong `.env` (nếu để trống lúc tạo mới, script sẽ sinh ngẫu nhiên và in một lần qua `generated_lecturer_password` — hãy đổi ngay trong `.env` hoặc giao diện Moodle).
3. Lấy Token giống 100% thực tế trên UTH Courses:
   **Ảnh đại diện → Tùy chọn (Preferences) → Khóa bảo mật (Security keys) → QuizGen AI Bridge Service** → sao chép mã Token và dán vào hộp thoại **Đẩy lên UTH Courses** trong QuizGen AI.
