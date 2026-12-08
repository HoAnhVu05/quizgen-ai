# QuizGen AI — Security, Reliability & CI/CD Compatibility Rules (Mandatory)

Mọi kỹ sư, cộng tác viên và mọi AI Agent khi thêm/sửa mã nguồn trong repository này **BẮT BUỘC** tuân thủ đầy đủ các quy tắc dưới đây để không tái phát lỗi bảo mật, không làm hỏng build Docker/VM và vượt qua cổng CI/CD (`deploy.yml` + `security-quality.yml` + SonarQube Cloud):

---

## 1. Frontend Security & Reliability (React / TypeScript)

1. **Web Storage (`localStorage` / `sessionStorage`) Safety (`tssecurity:S8475`):**
   - TUYỆT ĐỐI KHÔNG ghi trực tiếp token, profile, config hoặc chuỗi nhận từ API / form / URL vào `localStorage.setItem` hoặc `sessionStorage.setItem` khi chưa chuẩn hóa.
   - Phải dùng các hàm tái tạo chuỗi/object an toàn trong `src/utils/safeStorageValue.ts` (`normalizeAllowlistedAscii`, `normalizeSafeUnicodeText`, `sanitizeStorageProfile`, `serializeSafeStorageObject`).
   - Ngoại lệ có kiểm soát: dữ liệu câu hỏi trắc nghiệm / `examMeta` có chứa dấu toán học `<`, `>` (`App.tsx`, `workspaceSync.ts`) được giữ nguyên định dạng LaTeX, tuyệt đối không render qua `dangerouslySetInnerHTML`.
2. **URL, Cross-Origin & Request Forgery Guard (`tssecurity:S8476` / `S8480`):**
   - Production chạy **tách domain**: Frontend (`https://quizgenai.hoanhvu.id.vn`) và API Gateway (`https://api-quizgenai.hoanhvu.id.vn/api/v1` qua biến `VITE_API_BASE_URL`); còn Dev local dùng proxy `/api/v1`. Mọi URL API gọi từ Frontend PHẢI đi qua `apiClient`, `buildApiUrl(...)`, hoặc `resolveApiUrl(...)` (`src/services/apiClient.ts`), KHÔNG hardcode `http://localhost:800x`.
   - Khi ghép tham số query động (email, ID, tên file...), phải chuẩn hóa tham số qua `normalizeAllowlistedAscii(...)` và dùng `buildApiUrl(path, params)` (hoặc `new URL(...)` + `url.searchParams.set(...)` + **`.toString()`**). **CẤM TUYỆT ĐỐI** lấy `.pathname + .search` từ đối tượng `URL` của API hoặc tự nối `${window.location.origin}${API_BASE}` / `${window.location.origin}${fileUrl}` vì sẽ cắt/sai mất domain `api-quizgenai...` trên Production!
   - Không cấp, lưu hay làm mới token giả (`mock-jwt-*`) khi chưa qua guard `isMockAuthAllowedClient()` (`src/services/apiClient.ts`) — Production chỉ chấp nhận JWT thật từ Backend.
   - Mọi kết nối WebSocket phải đi qua `validateTrustedWsUrl` (`src/utils/securitySanitizer.ts`).
3. **Reliability & TypeScript Hygiene (`S2871`, `S9383`, `S6439`, `S3923`, `S7767`, `S6324`):**
   - Mọi `.sort()` trên mảng chuỗi PHẢI truyền comparator: `.sort((a, b) => a.localeCompare(b))`.
   - Mọi lời gọi hàm `async` hoặc `navigator.clipboard.writeText(...)` không `await` PHẢI gắn `void` ở đầu hoặc `.catch(() => {})`.
   - Trong JSX, không viết `{count && <Comp />}` với biến số (tránh rò số `0` ra giao diện); phải viết `{Boolean(count) && <Comp />}` hoặc `{count > 0 && <Comp />}`.
   - Cấm `|= 0` cho số thập phân (dùng `Math.trunc(...)`), cấm ký tự điều khiển trần trong regex literal (dùng `String.fromCharCode(...)`).
4. **Dependencies & Excel Safety:**
   - CẤM cài đặt lại `xlsx` (SheetJS) hoặc thư viện có CVE `Moderate+` khi chạy `npm audit --omit=dev`. Xuất/nhập Excel phải dùng `write-excel-file/browser` và `read-excel-file/browser`.

---

## 2. Backend Python, Docker & Azure VM Compatibility

1. **Non-Root Container (`appuser`, UID/GID `10001`):**
   - Mọi `Dockerfile` (`api-gateway/Dockerfile`, `services/*/Dockerfile`) PHẢI giữ `USER appuser`, có `HEALTHCHECK`, và cài đặt qua `pip install --require-hashes --only-binary :all: -r requirements.lock`.
   - Mọi file runtime, upload, log hoặc SQLite fallback PHẢI ghi vào `/app/data/` (thuộc quyền sở hữu `appuser` và được volume mount trên VM).
   - CẤM dùng `Path(__file__).resolve().parent.parent.parent` để `mkdir` (vì bên trong container `WORKDIR /app`, `.parent.parent.parent` trỏ thành `/` gốc gây `PermissionError` và làm gateway chết `502`), và CẤM ghi ra `/tmp` (`python:S5443`).
2. **Dependency Lockfile Sync:**
   - Khi thêm/nâng cấp gói Python trong `requirements.txt`, BẮT BUỘC cập nhật kèm hash SHA-256 Linux `x86_64` vào `requirements.lock` tương ứng của service đó trước khi push.
3. **Async & Datetime Reliability (`S6903`, `S7502`, `S7493`, `S7487`, `S5145`, `S5850`):**
   - CẤM dùng `datetime.utcnow()` (kể cả `default=datetime.utcnow` trong SQLAlchemy). Phải dùng `datetime.now(timezone.utc).replace(tzinfo=None)` (hoặc helper `_utc_now()` trả về naive UTC).
   - Khi gọi `asyncio.create_task(...)` chạy nền, PHẢI lưu task vào `set` toàn cục kèm `task.add_done_callback(...)` để tránh bị GC dọn mất giữa chừng.
   - Trong hàm `async def`, mọi thao tác ghi/đọc file đồng bộ hoặc `subprocess.run` PHẢI bọc qua `await asyncio.to_thread(...)`.
   - Không log trực tiếp dữ liệu chưa lọc `\r\n` từ user (`S5145`), không hardcode IP nội bộ/mật khẩu trong code seed (`S1313`).
4. **Dual-Mode Database & Environment Parity:**
   - Mọi truy vấn cross-service phải dùng `shared/db_compat.py` (tương thích cả PostgreSQL trên VM lẫn SQLite local).
   - Khi thêm biến môi trường mới, BẮT BUỘC cập nhật `.env.example` và thông báo người quản trị VM cập nhật `/opt/quizgen-ai/.env` (và Cloudflare Pages env nếu là `VITE_*`) trước khi merge vào `main`.
5. **Production GHCR Images, Pre-Deploy Backup & Auto-Rollback:**
   - Khi thêm/đổi tên microservice trong `docker-compose.yml`, PHẢI cập nhật đồng bộ `docker-compose.ghcr.yml`, `deploy/azure/deploy_vm.sh` (`APP_SERVICES` / `APP_CONTAINERS`), và matrix `build-and-push-images` trong `.github/workflows/deploy.yml`.
   - `deploy/azure/deploy_vm.sh` chạy `pg_dump` snapshot trước khi pull/recreate và tự động rollback về `last_good_image_tag` nếu `/health` lỗi; KHÔNG thay bằng `docker compose up --build` trực tiếp trên VM.

---

## 3. Team Workflow & Mandatory Pre-Push Verification

1. **Phân quyền & Luồng Pull Request (không cần SSH VM trên máy cộng tác viên):**
   - Cộng tác viên phát triển trên nhánh riêng tách từ `develop` (`feat/...` hoặc `fix/...`), chạy local bằng Docker hoặc `.env` dev riêng, rồi mở Pull Request vào `develop` / `main`.
   - Không push trực tiếp code chưa kiểm chứng lên `main`; chỉ `main` mới kích hoạt deploy production qua GitHub Actions Secrets.
2. **Kiểm tra bắt buộc trước khi commit / push:**
   - Frontend: `npm run check:ui-map`, `npx tsc --noEmit`, `npm test`, `npm audit --omit=dev` (0 Moderate/High/Critical).
   - Backend: `python -m compileall -q api-gateway/src shared services`, `python -m unittest discover -s tests/backend`.
   - Bổ sung Unit Test vào `tests/frontend/` hoặc `tests/backend/` khi thêm hàm nghiệp vụ / xử lý bảo mật mới.
