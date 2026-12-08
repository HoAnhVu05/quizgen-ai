# QuizGen AI — Hướng Dẫn Kỹ Thuật & Quy Trình Fix Lỗi Cho Dev 2 (Admin Portal + Docker Local)

> **Dành cho Dev 2 và Công cụ AI (Antigravity / Cursor / Claude Code / Codex / Copilot):**  
> File này là **tài liệu bắt buộc duy nhất** để dựng môi trường, sửa lỗi mảng **Admin (`7_Dev_Admin`)**, chạy **Docker giống 100% máy ảo Production**, và vượt qua toàn bộ cổng kiểm tra CI/CD trước khi mở Pull Request gửi Dev 1 merge vào `main`.

---

## LỆNH GIAO VIỆC MẪU ĐỂ DEV 2 ĐƯA THẲNG CHO AI

Bạn Dev 2 chỉ cần đính kèm file `docs/03_KIEM_THU_VA_CHAT_LUONG/02_HUONG_DAN_KY_THUAT_DEV2_ADMIN.md` này cho AI và nhắn:

> *"Hãy đọc kỹ toàn bộ `docs/03_KIEM_THU_VA_CHAT_LUONG/02_HUONG_DAN_KY_THUAT_DEV2_ADMIN.md` và tuân thủ tuyệt đối mọi quy tắc trong đó. Trước tiên giúp tôi: (1) Kiểm tra branch hiện tại, kéo code mới nhất từ `main` và tạo nhánh `fix/admin-...`; (2) Dựng môi trường `.env`, Frontend (`npm run dev`), và toàn bộ Backend + PostgreSQL 16 bằng Docker (`docker compose up -d --build`) rồi kiểm tra mọi container `Up/healthy`. Sau mỗi lần sửa lỗi theo mã trong tab `7_Dev_Admin`, bắt buộc rebuild Docker service liên quan, test lại trên `http://localhost:3000`, và chạy pass 100% toàn bộ lệnh kiểm chứng ở Mục 4 trước khi commit/push PR."*

---

## 1. Phân Công Phạm Vi & Nguyên Tắc Git (Chống Sập Production)

### 1.1. Nguyên tắc nhánh Git (BẮT BUỘC)
- Nhánh `main` đang gắn pipeline tự động [`.github/workflows/deploy.yml`](../../.github/workflows/deploy.yml): mỗi lần có push lên `main`, GitHub Actions sẽ tự động build 9 Docker images, đẩy lên GHCR, SSH vào Azure VM deploy và deploy Frontend lên Cloudflare Pages.
- **TUYỆT ĐỐI CẤM** commit hoặc push trực tiếp lên nhánh `main`.
- **Luồng làm việc chuẩn của Dev 2:**
  1. Kéo code mới nhất từ `main`:
     ```bash
     git fetch origin main
     git checkout main
     git pull --ff-only origin main
     ```
  2. Tách nhánh mới cho từng nhóm lỗi:
     ```bash
     git checkout -b fix/admin-<ma-loi-hoac-ten-ngan>
     ```
     *(Ví dụ: `fix/admin-t3-0042-vietqr-approve`)*
  3. Code + test Docker + chạy đủ bộ lệnh kiểm tra ở **Mục 4** → push nhánh `fix/...` và mở **Pull Request** để Dev 1 (Chủ repo) review & merge vào `main`.

### 1.2. Phạm vi code phụ trách của Dev 2
- **Nhận lỗi từ Google Sheet:** Chỉ theo dõi và cập nhật trên tab **`7_Dev_Admin`** (nhận lỗi từ `3_Tester3_Admin_Van_Hanh` và `4_Tester4_Admin_Noi_Dung`).
- **Khu vực code chính:**
  - Frontend Admin: `src/components/AdminPortalScreen.tsx`, `src/components/admin/*`
  - Backend Admin & dịch vụ liên quan: `services/admin-service/src/*`, `services/payment-service/src/*`, `services/support-service/src/*`, `services/auth-service/src/*`, `api-gateway/src/*`
- **Tránh xung đột với Dev 1:** Không tự ý sửa các màn hình Giảng viên (`src/components/*.tsx` ngoài Admin) hoặc `services/ai-service/*` (Quanta AI) nếu lỗi không yêu cầu, trừ trường hợp bắt buộc (phải ghi chú rõ trong PR).

---

## 2. Dựng Môi Trường Chạy Docker Y Hệt Production (Máy Trắng)

> **Tại sao Dev 2 BẮT BUỘC chạy Docker?**  
> Chạy bằng `docker-compose.yml` giúp máy bạn chạy đúng **PostgreSQL 16 + Redis + 9 container Linux non-root (`USER appuser`)** y hệt Azure VM. Mọi lỗi khác biệt SQLite vs Postgres, lỗi phân quyền Linux, hoặc thiếu hash trong `requirements.lock` sẽ lộ ra ngay trên máy bạn trước khi mở PR. **Bạn KHÔNG cần SSH vào Azure VM.**

### 2.1. Điều kiện cần cài trên máy
- **Git**
- **Docker Desktop** (đang bật Docker Engine)
- **Node.js 20+** (và `npm`)
- **Python 3.11+** (để chạy lệnh check cú pháp `compileall` và `unittest` trước khi push)

### 2.2. Cấu hình `.env` lần đầu
1. Copy file mẫu [`.env.example`](../../.env.example) thành `.env` ở thư mục gốc dự án:
   - Windows PowerShell: `Copy-Item .env.example .env`
   - macOS/Linux/Git Bash: `cp .env.example .env`
2. Nếu cần key test dịch vụ ngoài (Gemini API, Google OAuth, Gmail SMTP), hỏi Dev 1 gửi riêng qua tin nhắn bảo mật để điền vào `.env` local.
3. **TUYỆT ĐỐI KHÔNG** commit `.env`, `*.db`, `*.xlsx`, hoặc file key cá nhân lên Git.

### 2.3. Khởi động Backend + PostgreSQL 16 + Redis bằng Docker
```bash
docker compose up -d --build
```
- Lưu ý: Service `cloudflared` trong `docker-compose.yml` dùng `profiles: ["tunnel"]` nên mặc định **không chạy** trên máy bạn (không ảnh hưởng production).
- Kiểm tra toàn bộ container đã lên và khỏe mạnh:
  ```bash
  docker compose ps
  ```
  Tất cả container (`quizgen-postgres`, `quizgen-redis`, `quizgen-api-gateway`, `quizgen-auth-service`, `quizgen-document-service`, `quizgen-rag-service`, `quizgen-ai-service`, `quizgen-exam-service`, `quizgen-admin-service`, `quizgen-payment-service`, `quizgen-support-service`) phải ở trạng thái **`Up` / `healthy`**. API Gateway mở tại `http://127.0.0.1:8000`.
- Sau khi sửa code ở một service bất kỳ (ví dụ `admin-service`), chỉ cần rebuild lại đúng service đó:
  ```bash
  docker compose up -d --build admin-service
  ```
- Xem log khi debug lỗi Backend:
  ```bash
  docker compose logs -f --tail=100 admin-service api-gateway
  ```

### 2.4. Khởi động Frontend (Vite React)
```bash
npm install
npm run dev
```
- Frontend chạy tại **`http://localhost:3000`**.
- File [`vite.config.ts`](../../vite.config.ts) đã cấu hình sẵn proxy `/api` → `http://localhost:8000` và `/ws` → `ws://localhost:8000`, nên gọi API tự động đi xuyên qua Docker API Gateway.
- Lệnh `npm install` sẽ tự cài đặt git hook bảo vệ giao diện ở [`.githooks/pre-commit`](../../.githooks/pre-commit).

---

## 3. Quy Tắc Kỹ Thuật Bắt Buộc (Để Không Rớt CI / SonarQube / Docker VM)

AI của Dev 2 **BẮT BUỘC** tuân thủ các ràng buộc dưới đây theo [`AGENTS.md`](../../AGENTS.md) và [`.agents/rules/security-ci-compatibility-rules.md`](../../.agents/rules/security-ci-compatibility-rules.md):

### 3.1. Frontend (React / TypeScript)
1. **Cấm thư viện `xlsx`:** Tuyệt đối không cài lại `xlsx` (SheetJS). Mọi thao tác đọc/xuất Excel phải dùng `read-excel-file/browser` và `write-excel-file/browser`.
2. **An toàn Storage & URL (`tssecurity:S8475`, `S8476`, `S8480`):**
   - Không ghi thẳng chuỗi/object từ API, URL hoặc form vào `localStorage.setItem` / `sessionStorage.setItem` khi chưa làm sạch qua `src/utils/safeStorageValue.ts` (`normalizeAllowlistedAscii`, `normalizeSafeUnicodeText`, `sanitizeStorageProfile`, `serializeSafeStorageObject`).
   - **Tách domain Production (QUAN TRỌNG):** Production chạy Frontend (`https://quizgenai.hoanhvu.id.vn`) và Backend API (`https://api-quizgenai.hoanhvu.id.vn/api/v1` qua `VITE_API_BASE_URL`) ở **2 domain khác nhau** (chỉ local dev mới dùng proxy `/api/v1`). Mọi API call & URL tải/xem file PHẢI đi qua `apiClient`, `buildApiUrl(...)`, hoặc `resolveApiUrl(...)` (`src/services/apiClient.ts`), không hardcode `http://localhost:800x`.
   - Khi nối tham số query động (email, ID, tên file...), phải chuẩn hóa tham số qua `normalizeAllowlistedAscii(...)` và gọi `buildApiUrl(path, params)` (hoặc `new URL(...)` + `url.searchParams.set(...)` + **`.toString()`**). **CẤM TUYỆT ĐỐI** lấy `.pathname + .search` từ `URL` của API hay ghép `${window.location.origin}${API_BASE}` / `${window.location.origin}${fileUrl}` (sẽ làm mất domain `api-quizgenai...` trên Production và gãy tính năng khi lên web thật dù `localhost` vẫn chạy).
   - **Token giả (`mock-jwt-*`):** Không được tạo, lưu hay làm mới `mock-jwt-*` khi chưa qua guard `isMockAuthAllowedClient()` — Production chỉ dùng JWT thật từ Backend. Bài test tự động [`tests/frontend/crossOriginApiGuard.test.ts`](../../tests/frontend/crossOriginApiGuard.test.ts) trong `npm test` sẽ **chặn fail CI ngay** nếu vi phạm các quy tắc trên.
   - Mọi WebSocket URL phải qua `validateTrustedWsUrl` (`src/utils/securitySanitizer.ts`).
3. **Chuẩn TypeScript / SonarQube (`S2871`, `S9383`, `S6439`, `S3923`):**
   - Mọi `.sort()` trên mảng chuỗi **PHẢI** truyền comparator: `.sort((a, b) => a.localeCompare(b))`.
   - Trong JSX, **CẤM** viết `{count && <Comp />}` với biến số (tránh rò số `0` lên UI) → viết `{Boolean(count) && <Comp />}` hoặc `{count > 0 && <Comp />}`.
   - Mọi lời gọi hàm `async` hoặc `navigator.clipboard.writeText(...)` không `await` **PHẢI** gắn `void` phía trước (hoặc `.catch(() => {})`).
   - Không dùng `|= 0` cho số thập phân (dùng `Math.trunc(...)`).
4. **Quy tắc Quanta UI Address Registry (BẮT BUỘC cho CẢ Admin Portal lẫn User):**
   - Toàn bộ hệ thống (cả khu vực Giảng viên lẫn `src/components/AdminPortalScreen.tsx` & `src/components/admin/*`) hiện đã đạt 100% độ phủ và bị **khóa cứng toàn app (`--strict-all`)** để Quanta Admin AI điều khiển tới mọi tab/modal.
   - Khi thêm hoặc sửa bất kỳ `<button>`, `<a>`, `<input>`, `<textarea>`, `<select>`, `[role="button"]` nào trong Admin, **BẮT BUỘC**:
     1. Gắn `data-testid` duy nhất theo chuẩn kebab-case (`admin-<zone>-<action>`), **đặt `data-testid` ngay đầu thẻ** (trước `onClick={() => ...}`) và chạy `node scripts/check_ui_address_map.cjs --suggest admin <zone> <action>` nếu cần kiểm tra trùng ID.
     2. Đăng ký ngay ID mới vào [`src/config/quantaUIAddressMap.json`](../../src/config/quantaUIAddressMap.json) dưới đúng zone Admin (`admin.overview`, `admin.users`, `admin.payments`, `admin.exams`, `admin.library`, `admin.support`, `admin.audit`, `admin.services`, hoặc zone modal tương ứng; nếu mở tab/modal mới thì thêm cả zone mới với `screen: "admin_portal"`), kèm **`label` tiếng Việt tự nhiên rõ chức năng thật** (>= 8 ký tự, cấm đặt `"Thao tác ..."`).
     3. Với nút/ô lặp trong `.map(...)`, đặt `data-testid={`admin-...-${item.id}-btn`}` và đăng ký 1 mục `"isDynamic": true` kèm `selector: "[data-testid^=\"admin-...-\"]"` trong `quantaUIAddressMap.json`.
   - Nếu quên gắn `data-testid` hoặc quên đăng ký vào `quantaUIAddressMap.json` ở Admin, `.githooks/pre-commit`, `npm run check:ui-map` và `npm run build` sẽ **báo ERROR chặn commit & build ngay**.
   - Không dùng `window.confirm` / `window.alert` / `window.prompt` cho luồng mới; dùng React Modal có `data-testid` chuẩn.

### 3.2. Backend Python, PostgreSQL 16 & Docker Non-Root
1. **Container chạy quyền giới hạn `USER appuser` (`UID/GID 10001`):**
   - Mọi `Dockerfile` phải giữ `USER appuser`, giữ `HEALTHCHECK`, và cài qua `pip install --require-hashes --only-binary :all: -r requirements.lock`.
   - Mọi file runtime/upload/log **PHẢI** ghi vào `/app/data/`. **CẤM** ghi vào `/tmp` (`S5443`) và **CẤM** dùng `Path(__file__).resolve().parent.parent.parent` để tạo thư mục (vì trong container `WORKDIR /app`, nó sẽ trỏ thành `/` gốc gây `PermissionError` → lỗi 502).
2. **Đồng bộ Lockfile (`requirements.lock`):**
   - Nếu thêm hoặc nâng cấp gói Python trong `requirements.txt` của service nào, **BẮT BUỘC** cập nhật kèm SHA-256 hash bản Linux `x86_64` vào file `requirements.lock` tương ứng của service đó rồi test `docker compose build <service>` thành công trước khi push.
3. **Async & Datetime (`S6903`, `S7502`, `S7487`, `S5145`):**
   - **CẤM `datetime.utcnow()`** (kể cả `default=datetime.utcnow` trong SQLAlchemy) → dùng `datetime.now(timezone.utc).replace(tzinfo=None)` hoặc helper `_utc_now()`.
   - Trong `async def`, mọi đọc/ghi file đồng bộ hoặc `subprocess.run` phải bọc trong `await asyncio.to_thread(...)`.
   - `asyncio.create_task(...)` phải lưu task vào `set` toàn cục kèm `task.add_done_callback(...)`.
   - Không log trực tiếp input chưa lọc `\r\n` từ user (`S5145`). Không hardcode IP/mật khẩu thật trong code seed.
4. **PostgreSQL 16 & An toàn dữ liệu đang chạy trên VM:**
   - Truy vấn DB phải tương thích PostgreSQL 16 (dùng SQLAlchemy ORM hoặc `shared/db_compat.py`), tránh cú pháp riêng của SQLite (`AUTOINCREMENT`, `INSERT OR REPLACE`, `strftime`, ...).
   - **QUAN TRỌNG VỀ SCHEMA DB:** Postgres trên máy ảo Production **đã có dữ liệu thật**. Nếu fix lỗi cần thêm cột mới vào bảng đã tồn tại, không chỉ sửa model SQLAlchemy `CREATE TABLE IF NOT EXISTS` (vì bảng cũ không tự mọc thêm cột!) — phải viết migration hoặc lệnh `ALTER TABLE ... ADD COLUMN IF NOT EXISTS ...` an toàn khi khởi động service, và test thử trên Postgres đang có dữ liệu sẵn trong Docker.
   - **Biến môi trường mới:** Nếu bắt buộc thêm biến `.env` mới, phải cập nhật `.env.example` và ghi nổi bật ngay đầu Pull Request để Dev 1 cập nhật `/opt/quizgen-ai/.env` trên VM (hoặc Cloudflare Pages nếu là `VITE_*`) trước khi merge vào `main`.

---

## 4. Checklist Kiểm Chứng Bắt Buộc Trước Khi Commit & Mở PR

AI của Dev 2 **PHẢI** tự chạy toàn bộ các bước sau trên code cuối cùng và xác nhận **0 lỗi** trước khi commit/push:

### 4.1. Kiểm tra tự động (giống hệt job `validate` trong CI)
```bash
npm run check:ui-map
npx tsc --noEmit
npm test
npm audit --omit=dev
python -m compileall -q api-gateway/src shared services
python -m unittest discover -s tests/backend -v
```
*(Nếu dùng Windows CMD/PowerShell bị kẹt `npx`, chạy `cmd /c "npx tsc --noEmit"`)*

### 4.2. Kiểm tra chạy thật trên Docker + Frontend local
1. Rebuild & chạy container đã sửa:
   ```bash
   docker compose up -d --build
   docker compose ps
   ```
   Xác nhận không có container nào `Exited` / `Restarting` / `unhealthy`, và log không có `Traceback` hay `PermissionError`.
2. Mở `http://localhost:3000`, đăng nhập Admin và **test lại đúng bước bị lỗi** được mô tả ở tab `7_Dev_Admin`, xác nhận đã sửa triệt để cả trên UI và sau khi bấm `F5`.
3. Bổ sung unit test mới vào `tests/frontend/` hoặc `tests/backend/` nếu vừa sửa một logic nghiệp vụ hoặc lỗi bảo mật quan trọng.

---

## 5. Quy Chuẩn Commit, Mở Pull Request & Cập Nhật Google Sheet

1. **Stage đúng file (CẤM `git add .` hoặc `git add -A`):**
   ```bash
   git status
   git add <duong-dan-file-1> <duong-dan-file-2>
   git commit -m "[SCRUM-xx] Fix <mo ta ngan gon loi admin>"
   git push -u origin fix/admin-<ten-nhanh>
   ```
2. **Nội dung Pull Request gửi Dev 1 review & merge vào `main`:**
   - **Mã lỗi trên Sheet:** `T3-xxxx` / `T4-xxxx` (từ tab `7_Dev_Admin`)
   - **Nguyên nhân & Cách sửa:** Ngắn gọn, kèm danh sách file đã sửa
   - **Kết quả kiểm tra:** Xác nhận đã pass đủ `check:ui-map`, `tsc --noEmit`, `npm test`, `compileall`, `unittest`, và `docker compose up -d --build`
   - **Cảnh báo hạ tầng (Bắt buộc ghi rõ Có / Không):**
     - Có thêm biến môi trường mới trong `.env.example` không? (`Không` / `Có: tên biến...`)
     - Có thay đổi schema / cột DB mới cần migration không? (`Không` / `Có: mô tả...`)
3. **Cập nhật Google Sheet `Manual Testing`:**
   - Lúc đang làm: tại tab **`7_Dev_Admin`**, đổi cột `J` sang `Đang sửa`.
   - Sau khi Dev 1 báo đã merge PR vào `main` và deploy xong lên production: đổi cột `J` sang **`Đã sửa - Chờ test lại`** và ghi mã commit/PR vào cột `K` để Tester (Đức / Cường) test lại.
