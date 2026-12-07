# Ops Runbook: Triển Khai, Sao Lưu & Khôi Phục Hệ Thống (Azure VM + GHCR + Cloudflare)

> **Áp dụng cho:** DevOps / Trưởng nhóm (`Hồ Anh Vũ`) khi vận hành Production tại `quizgenai.hoanhvu.id.vn` và xử lý sự cố hạ tầng.  
> **Script gốc:** [`deploy/azure/deploy_vm.sh`](../../deploy/azure/deploy_vm.sh), [`docker-compose.yml`](../../docker-compose.yml), [`.github/workflows/deploy.yml`](../../.github/workflows/deploy.yml).

---

## 1. Kiến trúc Triển khai CI/CD Tự động (`push -> main`)

1. **GitHub Actions (`.github/workflows/deploy.yml`):**
   - Mỗi lần code được merge vào `main`, workflow build **9 Docker images** (`api-gateway`, `auth-service`, `document-service`, `rag-service`, `ai-service`, `exam-service`, `admin-service`, `payment-service`, `support-service`) và push lên **GitHub Container Registry (`ghcr.io/hoanhvu05/quizgen-*`)** gắn tag commit SHA.
   - Frontend (`Vite build`) được deploy song song lên **Cloudflare Pages** (`quizgenai.hoanhvu.id.vn`).
2. **Triển khai lên Azure VM (`deploy/azure/deploy_vm.sh`):**
   - VM **không tự `docker build`** (tránh nghẽn RAM/CPU), chỉ chạy `docker compose -f docker-compose.yml -f docker-compose.ghcr.yml --profile tunnel pull`.
   - Mọi container ứng dụng đều chạy với **`USER appuser` (`UID 10001`)** trên volumes (`/app/data` cho `doc_data`, `rag_data`, `ai_data`, `support_data`).
   - Toàn bộ lưu lượng đi qua **Cloudflare Tunnel (`quizgen-cloudflared`)** — cổng `8000` (`api-gateway`) và `6379` (`redis`), `5433` (`postgres`) chỉ bind trên `127.0.0.1` của VM, không mở public IP.

---

## 2. Cơ chế Sao lưu Tự động (Pre-Deploy Backup) & Tự Phục hồi (Auto-Rollback)

| Bước trong `deploy_vm.sh` | Cơ chế thực hiện | Xử lý khi gặp lỗi |
| :--- | :--- | :--- |
| **1. Pre-deploy Snapshot** | Kiểm tra `pg_isready` → chạy `pg_dump -Fc` lưu vào `/opt/quizgen-backups/pre_deploy_<commit>_<time>.dump` (giữ tối đa 10 bản mới nhất) | Nếu `pg_dump` lỗi hoặc ra file rỗng → **HỦY DEPLOY NGAY**, nhắn Telegram cảnh báo, giữ nguyên container cũ |
| **2. Off-site Backup Telegram** | Nếu file `.dump ≤ 45MB` (`47.185.920 bytes`) → upload trực tiếp lên nhóm Telegram quản trị | Nếu `> 45MB`, gửi tin nhắn báo chỉ lưu snapshot trên Azure VM |
| **3. Fix Volume Permission** | Đảm bảo UID `10001:10001` sở hữu 4 volume runtime (`doc`, `rag`, `ai`, `support`) | Tránh lỗi `PermissionError` sau khi đổi user `non-root` |
| **4. Healthcheck 2 lần liên tiếp** | Kiểm tra `http://127.0.0.1:8000/health` + 9 container đều `running=true`, `restarting=false` trong 20 lần thử (`5s`/lần), yêu cầu đạt **2 lần liên tiếp (`stable >= 2`)** | Nếu trượt → **Auto-Rollback** về `last_good_image_tag` cũ và gửi cảnh báo Telegram |

---

## 3. Lệnh Vận hành Nhanh & Xử lý Sự cố Thường gặp (SOP Sự cố)

### 3.1. Kiểm tra nhanh trạng thái cụm Backend trên Azure VM
```bash
# Xem trạng thái toàn bộ 11-12 container (9 app + postgres + redis + cloudflared)
docker compose -f docker-compose.yml -f docker-compose.ghcr.yml --profile tunnel ps

# Kiểm tra cổng API Gateway cục bộ
curl -fsS http://127.0.0.1:8000/health

# Xem log lỗi gần nhất của 1 service cụ thể (vd: ai-service hoặc payment-service)
docker compose logs --tail=120 ai-service
```

### 3.2. Khôi phục Database từ file Backup `.dump`
```bash
# 1. Liệt kê các bản snapshot trước deploy
ls -lh /opt/quizgen-backups/pre_deploy_*.dump

# 2. Khôi phục bản dump cụ thể vào PostgreSQL 16 (CẨN TRỌNG — ghi đè DB hiện tại)
docker exec -i quizgen-postgres pg_restore -U quizgen -d quizgen_db --clean --if-exists < /opt/quizgen-backups/pre_deploy_<ten_file>.dump
```

### 3.3. Lịch ngủ Tiết kiệm Credit Azure for Students (`21:00–07:00 GMT+7`)
- Trong giai đoạn dùng `$100` Azure for Students, VM có lịch bật ban ngày / tắt ban đêm (`21:00–07:00 GMT+7`) — lưu ý kiểm tra trong `.github/workflows/security-quality.yml` (OWASP ZAP tự bỏ qua có thông báo nếu VM đang ngủ).
- **Trước buổi thuyết trình hoặc Pilot đông người:** Bật VM liên tục trước 30 phút, chạy `curl https://api-quizgenai.hoanhvu.id.vn/health` và kiểm tra số lượng key còn quota trong `GEMINI_API_KEYS`.

---

## 4. Danh mục Biến Môi trường Bắt buộc (`.env` trên VM & GitHub Secrets)

Tham chiếu nền tại [`.env.example`](../../.env.example) và [`docker-compose.yml`](../../docker-compose.yml):

| Nhóm biến | Tên biến môi trường | Ghi chú bảo mật |
| :--- | :--- | :--- |
| **Core & Auth** | `ENVIRONMENT=production`, `ALLOW_MOCK_AUTH=false`, `SECRET_KEY`, `INTERNAL_GATEWAY_SECRET` | **Bắt buộc thay `SECRET_KEY` mạnh trên Production**; không bật `ALLOW_MOCK_AUTH=true` |
| **Database & Redis** | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `REDIS_URL` | `postgres` lắng nghe `127.0.0.1:5433` nội bộ VM |
| **AI (Gemini)** | `GEMINI_API_KEY`, `GEMINI_API_KEYS` *(nhiều key cách nhau dấu phẩy để xoay vòng)*, `AI_MODEL=gemini-2.5-flash` | Bảo mật trên VM `.env`, **không** commit vào Git |
| **Google OAuth & SMTP** | `VITE_GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` | Dùng Gmail App Password; giới hạn `~500` mail/ngày Free Tier |
| **Thanh toán PayOS / VietQR** | `VIETQR_BANK_ID`, `VIETQR_BANK_NAME`, `VIETQR_ACCOUNT_NO`, `VIETQR_ACCOUNT_NAME`, `PAYOS_CLIENT_ID`, `PAYOS_API_KEY`, `PAYOS_CHECKSUM_KEY`, `PAYMENT_WEBHOOK_SECRET` | Kiểm tra chữ ký webhook & idempotency log trước khi nâng gói |
| **LiveKit Huddle & Tunnel** | `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `CLOUDFLARE_TUNNEL_TOKEN` | Theo dõi mức dùng giờ gọi LiveKit hàng tháng |
| **Backup & CI/CD** | `GHCR_USER`, `GHCR_TOKEN`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `SONAR_TOKEN` | Lưu trong **GitHub Secrets** / cấu hình VM |
