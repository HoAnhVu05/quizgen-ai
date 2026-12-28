# Moodle 4.5 Demo Environment (UTH Courses Simulation)

Thư mục độc lập dựng **Moodle 4.5 LTS** (`erseco/alpine-moodle:4.5` + `mariadb:10.11.11`) kèm sẵn plugin `local_quizgen_bridge` được đóng gói trực tiếp trong `Dockerfile`.

## Cách chạy trên máy bất kỳ (3 bước)

1. Tạo file `.env` từ mẫu:
   ```bash
   cd moodle-demo
   cp .env.example .env
   ```
2. Build & khởi chạy container (cổng mặc định `8088`, không đụng `3000` hay `8000–8008`):
   ```bash
   docker compose up -d --build
   ```
3. Đợi Moodle cài đặt xong lần đầu (~1–2 phút), chạy script khởi tạo idempotent để đăng ký plugin, bật REST Web Services, tạo 2 khóa học mẫu UTH và lấy Token:
   - Linux / macOS / Git Bash:
     ```bash
     sh scripts/init-moodle.sh
     ```
   - Windows PowerShell:
     ```powershell
     docker exec quizgen-moodle-app sh -c "sed -i 's/\$CFG->reverseproxy\s*=\s*false;/\$CFG->reverseproxy = true;/' /var/www/html/config.php"
     docker exec quizgen-moodle-app php /var/www/html/admin/cli/upgrade.php --non-interactive
     docker cp scripts/setup_moodle_demo.php quizgen-moodle-app:/tmp/setup_moodle_demo.php
     docker exec quizgen-moodle-app php /tmp/setup_moodle_demo.php
     ```

Sau khi chạy xong, mở `http://localhost:8088` (tài khoản `admin` / `Admin@123456!`) hoặc dùng Token vừa in ra trong giao diện **Đẩy lên UTH Courses** của QuizGen AI.
