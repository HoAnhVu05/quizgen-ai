# Báo Cáo Kiểm Thử Hệ Thống (UAT, Tự Động Hóa & Bảo Mật CI/CD) — QuizGen AI

> **Tài liệu thuộc phân khu `03_KIEM_THU_VA_CHAT_LUONG/`** — tổng hợp khung kiểm thử tự động, quy trình UAT đang vận hành trên Google Sheets và các cổng kiểm soát bảo mật CI/CD.  
> **Tài liệu chi tiết cùng thư mục:** [`01_KE_HOACH_MANUAL_TESTING_VA_QUANTA_BENCHMARK.md`](./01_KE_HOACH_MANUAL_TESTING_VA_QUANTA_BENCHMARK.md) · [`02_HUONG_DAN_KY_THUAT_DEV2_ADMIN.md`](./02_HUONG_DAN_KY_THUAT_DEV2_ADMIN.md) · [`google_sheets_two_way_sync.gs`](./qa_manual/google_sheets_two_way_sync.gs).

---

## 1. Chiến lược Kiểm thử 4 Tầng (4-Layer QA Pyramid)

| Tầng kiểm thử | Công cụ / Script thực tế trong repo | Phạm vi kiểm chứng | Mức độ khóa cứng |
| :--- | :--- | :--- | :--- |
| **Tầng 1: UI Contract & Type Safety** | `npm run check:ui-map` (`scripts/check_ui_address_map.cjs`) + `npx tsc --noEmit` | Mọi nút/ô nhập tương tác có `data-testid` duy nhất, đăng ký đủ vào `quantaUIAddressMap.json` (`86` zones, `1.099` elements) & nhãn tiếng Việt chuẩn | **Khóa cứng ở `.githooks/pre-commit` & `npm run build`** |
| **Tầng 2: Unit Test (Frontend + Backend)** | **Vitest** (`tests/frontend/*.test.ts` — 5 bộ test: `huddleRoomId`, `safeStorageValue`, `securitySanitizer`, `systemConfigAndSync`, `vietnameseFontUtils`) + **`unittest`/`pytest`** (`tests/backend/test_db_compat.py`) | Sanitizer chống XSS/URL injection, Huddle Room ID đối xứng, tương thích SQLite/PostgreSQL 16, xử lý font PDF tiếng Việt | Chạy trước mọi PR & tích hợp coverage lên SonarQube |
| **Tầng 3: DB Migration & Concurrency** | `scripts/[SCRUM-90]_test_db_multimodal_questions.py` & `scripts/[SCRUM-94]_test_db_views_and_stress.py` | Đồng bộ DDL + ORM + `DATABASE_SPECIFICATION.md` + giả lập 50 luồng đồng thời (`0` deadlock) | Kiểm tra trước khi thay đổi schema/migration SQL |
| **Tầng 4: Manual UAT & Quanta 100-Prompt** | Google Sheet 9-tab đồng bộ 2 chiều (`1.295` mục UI thật + `100` câu benchmark Quanta AI) | Toàn bộ luồng Giảng viên 4 bước, Q-Group Huddle, Thanh toán VietQR, Admin 2FA, Moderation & AI Copilot | **Điều kiện nghiệm thu trước khi Pilot & Go-live** |

---

## 2. Cơ cấu Phân công & Đồng bộ Lỗi UAT (4 Tester + 2 Dev)

Toàn bộ danh sách kiểm thử thủ công được rà soát thẳng từ mã nguồn `.tsx` (loại bỏ container tĩnh không bấm được & tab chết, tách riêng cột `Ghi chú` `I` và `Ảnh chụp lỗi` `J` hỗ trợ đồng bộ ảnh `CellImage`):

| Tab trên Google Sheet | Người phụ trách | Số lượng mục | Luồng kiểm thử chính | Tự động đẩy lỗi sang |
| :--- | :--- | :---: | :--- | :--- |
| `1_Tester1_Khao_Thi (Hiệu)` | **Huỳnh Hồ Hiệu Hiệu** | `450` | Login, Đăng ký, Dashboard, Bước 1→4, PDF Snipper, Studio Vẽ Sơ đồ | `6_Dev_GiaoDien_Chung` |
| `2_Tester2_Cong_Tac_Thanh_Toan (Hân)` | **Bích Đàng Bảo Hân** | `425` | Header, Sidebar, Hồ sơ, Bảng giá VietQR, Q-Group Huddle, Diễn đàn, Hỗ trợ, Quanta AI, Trình xem File | `6_Dev_GiaoDien_Chung` |
| `3_Tester3_Admin_Van_Hanh (Đức)` | **Ngô Phạm Công Đức** | `286` | Header Admin, 2FA 2 bước, Tổng quan, Pipeline & 9 Service, Doanh thu/Voucher/Gói cước, Users/Excel/RBAC, Audit Log, Giao diện | `7_Dev_Admin (Tân)` |
| `4_Tester4_Admin_Noi_Dung (Cường)` | **Nguyễn Đức Cường** | `134` | Đề thi, Kho Giáo trình, Kiểm duyệt nội dung, Diễn đàn/Q-Group Admin, Phiếu Hỗ trợ, AdminQuantaCopilot | `7_Dev_Admin (Tân)` |
| `5_Quanta_100_Cau_Test (Cường)` | **Nguyễn Đức Cường** | `100` | Chấm điểm `0 / 0,5 / 1` trên 100 câu (giao tiếp, RAG, tạo đề, Q-Group, phân quyền, an toàn xác nhận trước khi xóa) | `8_Dev_Quanta_AI` (mọi câu `< 1đ`) |

---

## 3. Hệ thống Quét Bảo mật & Chất lượng Tự động (CI/CD Security Gates)

Được cấu hình tại [`.github/workflows/security-quality.yml`](../../.github/workflows/security-quality.yml) chạy tự động trên mỗi `PR` vào `develop`/`main`, mỗi `push` lên `main`, và định kỳ Thứ Hai hàng tuần (`09:00 GMT+7`):

1. **Trivy FS Scan (`aquasecurity/trivy-action@v0.36.0`):** Quét lỗ hổng thư viện (`vuln`), rò rỉ khóa bí mật (`secret`), và lỗi cấu hình Docker (`misconfig`) → xuất SARIF lên GitHub Security & **chặn build (`exit-code: 1`)** nếu có bí mật rò rỉ hoặc CVE mức `CRITICAL`.
2. **Bandit Python SAST:** Quét toàn bộ `api-gateway/src`, `shared`, `services` → **chặn build** nếu phát hiện lỗi bảo mật mức `HIGH` (`bandit ... -lll`).
3. **Frontend `npm audit`:** Quét các gói production (`npm audit --omit=dev --audit-level=moderate`).
4. **OWASP ZAP Baseline DAST:** Quét động trực tiếp lên website chạy thật `https://quizgenai.hoanhvu.id.vn` khi Azure VM đang online và kiểm tra HTTP Security Headers.
5. **SonarQube Cloud (`HoAnhVu05_quizgen-ai`):** Tổng hợp báo cáo coverage từ `Vitest` và `pytest` cùng phân tích chất lượng mã nguồn (kích hoạt tự động khi cấu hình `SONAR_TOKEN`).

---

## 4. Khung Bảng Ghi nhận Nghiệm thu UAT (Điền sau khi Tester chốt 100%)

| Hạng mục nghiệm thu | Chỉ tiêu kỳ vọng | Kết quả đợt 1 *(07/12/2026)* | Kết quả chốt nghiệm thu *(Cập nhật khi đóng đợt QA)* | Trạng thái |
| :--- | :---: | :---: | :---: | :---: |
| **Tỷ lệ PASS UAT giao diện chính (Tab 1 + Tab 2 = `875` mục)** | `≥ 95%` (`0` lỗi Critical) | Đang chạy test thực tế | *(Cập nhật sau chốt UAT)* | 🟡 Đang test |
| **Tỷ lệ PASS UAT cổng Admin (Tab 3 + Tab 4 = `420` mục)** | `≥ 95%` (`0` lỗi Critical) | Đang chạy + fix `[SCRUM-211]` | *(Cập nhật sau chốt UAT)* | 🟡 Đang test |
| **Điểm Quanta AI 100-Prompt Benchmark (Tab 5)** | `≥ 90 / 100 điểm` (`0` lỗi an toàn) | Chờ chạy full 100 câu | *(Cập nhật sau chốt UAT)* | ⚪ Chờ chấm |
| **Automated Unit & Schema Checks** | `check:ui-map`, `tsc`, `Vitest`, `test_db_compat` PASS `100%` | Đạt cổng pre-commit & CI | *(Xác nhận tại commit phát hành)* | 🟢 Sẵn sàng |

---

## 5. Nhật ký Các Hạng mục Đã Sửa Của Dev 2 (Nguyễn Văn Tân — `07/12/2026`)

> **Nhánh nguồn:** `origin/feature/upload-from-nguyentann-20261030` (đã merge `origin/develop` `2cb4c7c` tại `f299903`, gồm **`15` non-merge commits**: `6b067b6` → `bd756a2`, **45 tệp thay đổi**, `+4.202 / -1.359` dòng).  
> **Trạng thái nhánh:** Đã merge vào `develop` và đẩy lên `main` (`07/12/2026`), sẵn sàng re-test trên web production.

| STT | Commit | Giờ (07/12) | Hạng mục đã sửa / bổ sung | Tệp chính liên quan | Đồng bộ QA Sheet (`7_Dev_Admin`) |
| :---: | :--- | :---: | :--- | :--- | :--- |
| 1 | `6b067b6` | `09:35` | Gộp cụm việc trước đó (33 tệp, `+1.766/-874`): xử lý Ticket/Community phía server ở Quanta Admin (`admin_quanta_agent.py` + `quantaAdminExecutor.ts`), Pipeline đọc chunks/vectors & `generation_jobs` thật (`theme_pipelines.py`), audit IP thật & tự kiểm tra DB (`monitoring_audit.py`), RBAC đọc thẳng `admin.db` (`AdminRbacTab.tsx`), dọn bớt phần dư ở `power_controls.py`, user mới/rỗng nhận `0` token + thanh token cá nhân ở Bảng giá (`token_quota.py`, `PricingPlansModal.tsx`), gọn badge `TopHeader.tsx` & `/register` trả JWT (`auth-service`, `RegisterScreen.tsx`) | `TopHeader.tsx`, `PricingPlansModal.tsx`, `AdminRbacTab.tsx`, `AdminModerationPanel.tsx`, `quantaAdminExecutor.ts`, `admin-service`, `token_quota.py`, `auth-service` | `SCRUM-211-02` *(Đã sửa)* |
| 2 | `0da3da9` | `09:55` | Chuẩn hóa truy vấn kiểm tra bảng Postgres 16 (`is_postgres_active` + `information_schema.tables`), `datetime.now(timezone.utc)`, làm sạch URL query (`new URL()`) | `analytics_power.py`, `monitoring_audit.py`, `token_management.py`, `token_quota.py`, `App.tsx`, `PricingPlansModal.tsx`, `quantaAdminExecutor.ts` | `SCRUM-211-01` *(Đã sửa)* |
| 3 | `9dd8585` | `10:48` | Bổ sung trục tung Y-axis, mốc chia nguyên đẹp (`computeNiceYAxisMax`/`formatYAxisTick`) & đường lưới cho biểu đồ xu hướng Admin + thêm unit test `chartAxisUtils.test.ts` | `AdminExecutiveCharts.tsx`, `AdminMiniCharts.tsx`, `chartAxisUtils.ts`, `tests/frontend/chartAxisUtils.test.ts` | `T3-0058..T3-0061` *(Đã sửa)* |
| 4 | `0a0e1cb` | `11:06` | Gắn điều hướng chuyển tab Admin tương ứng cho 6 thẻ chỉ số telemetry + 5 thẻ KPI đầu trang + đăng ký đủ `data-testid` | `AdminExecutiveCharts.tsx`, `AdminOverviewTab.tsx`, `quantaUIAddressMap.json` | `SCRUM-211-03` *(Đã sửa)* |
| 5 | `a55d412` | `11:27` | Đồng bộ 100% số liệu thật PostgreSQL 16 (sửa `tokenUsagePercent Decimal*float`, `CAST(created_at AS TEXT)` ở `dailyActivity`, `_normalize_bloom_label`, lọc user xóa mềm ở `AdminUsersTab`, bỏ fallback SLA `100%` ở `AdminSupportTab`) | `admin-service/src/main.py`, `monitoring_audit.py`, `token_management.py`, `users.py`, `AdminUsersTab.tsx`, `AdminSupportTab.tsx` | `SCRUM-211-04` *(Đã sửa)* |
| 6 | `7be8ec5` | `11:38` | Mở rộng Heatmap sang Tuần/Tháng/Năm đúng giờ `UTC+7` (`_to_vn_naive`), tách 3 thanh chỉ số theo Khoa + `planConcentrations` | `analytics_power.py`, `AdminExecutiveCharts.tsx`, `AdminOverviewTab.tsx`, `quantaUIAddressMap.json` | `SCRUM-211-05` *(Đã sửa)* |
| 7 | `fb67c3d` | `13:31` | Xếp hạng Top Giáo trình theo số liệu dùng thật (`questionsCount`, `aiJobsCount`, `retrievalsCount`, `pages`) kèm 3 nút chọn tiêu chí | `analytics_power.py`, `AdminExecutiveCharts.tsx`, `quantaUIAddressMap.json` | `SCRUM-211-06` *(Đã sửa)* |
| 8 | `2a221cf` | `13:42` | Công khai công thức xếp hạng Top Giảng viên (`5×TL + 4×Đề + 1×Câu + 1×Phiên`), lọc bỏ tài khoản admin/đã xóa + 4 tab sắp xếp | `analytics_power.py`, `AdminExecutiveCharts.tsx`, `quantaUIAddressMap.json` | `SCRUM-211-07` *(Đã sửa)* |
| 9 | `91e6201` | `13:54` | Đổi nhãn `"Trắc nghiệm 4 chọn"` → `"Trắc nghiệm đơn"`, đối chiếu `exams.questions_snapshot` & `exams.questions` để thống kê đủ cả 7 dạng câu hỏi chuẩn + sửa thanh Bloom `0%` | `analytics_power.py`, `AdminExecutiveCharts.tsx` | `SCRUM-211-08` *(Đã sửa)* |
| 10 | `0d88a81` | `14:14` | Sửa responsive mobile (`< md`) modal Chi tiết 360° Người dùng: tab cuộn ngang, bọc bảng `overflow-x-auto`, nâng lên `z-[60]` không bị Quanta đè | `AdminPortalScreen.tsx` | `SCRUM-211-09` *(Đã sửa)* |
| 11 | `24913fb` | `14:32` | Không fallback im lặng khi gửi OTP SMTP thất bại ở Quên mật khẩu (`HTTP 503`) và chặn nhảy bước 2 trong `LoginScreen.tsx` (cả Quên mật khẩu & Admin 2FA) | `services/auth-service/src/main.py`, `src/components/LoginScreen.tsx` | `SCRUM-211-10` *(Đã sửa)* |
| 12 | `17a90b9` | `14:45` | Sửa lỗi **`NameError` biến `req`** trong `GET /exams/{exam_id}/download`, đọc fallback `questions_snapshot`, hiện thông báo lỗi JSON chi tiết trong `AdminExamPreviewModal.tsx` & gắn 4 `data-testid` (`T4-0015..T4-0017`) | `services/exam-service/src/main.py`, `src/components/admin/AdminExamPreviewModal.tsx`, `quantaUIAddressMap.json` | **`T4-0015`, `T4-0016`, `T4-0017`** *(Đã cập nhật sang Chờ test lại)* |
| 13 | `dacdf76` | `15:13` | Nối luồng **Mã giảm giá (Voucher)** từ Admin sang Bảng giá & VietQR Giảng viên (`POST /vouchers/validate`, lưu `voucher_code`/`discount_percent`/`original_amount_vnd`, tự kích hoạt gói đơn `0đ`, tăng `used_count` khi `COMPLETED`, gắn 3 `data-testid`) | `services/payment-service/src/main.py`, `PricingPlansModal.tsx`, `PaymentQRModal.tsx`, `quantaUIAddressMap.json`, `src/types/index.ts` | `SCRUM-211-11` *(Đã sửa)* |
| 14 | `924dab8` | `15:23` | Thêm phân trang & bộ chọn số dòng/trang (`8 / 15 / 30 / 50`) cho bảng lịch sử đơn hàng & giao dịch ở `AdminPaymentsTab.tsx` (kèm 3 `data-testid` nút Trước/Sau/Chọn dòng) | `AdminPaymentsTab.tsx`, `quantaUIAddressMap.json` | — *(Đã sửa)* |
| 15 | `bd756a2` | `15:38` | Loại trừ đơn Admin duyệt thủ công (`ADMIN_*`) khỏi doanh thu thực tế (`analytics_power.py`, `power_controls.py`, `payment-service`), hiển thị hạn mức Token AI trên từng thẻ gói & thêm tùy chọn Token **Vô hạn (`999_999_999`)** | `analytics_power.py`, `power_controls.py`, `token_quota.py`, `payment-service`, `AdminPortalScreen.tsx`, `PricingPlansModal.tsx`, `AdminPaymentsTab.tsx`, `src/types/index.ts` | — *(Đã sửa)* |

### Lưu ý khi Review & Merge nhánh của Tân vào `develop` / `main`:
1. **Kết quả kiểm tra tĩnh thực tế sau khi merge nhánh Tân:**
   - `src/config/quantaUIAddressMap.json` hợp lệ JSON (`86` zones, `1.131` elements — bổ sung đầy đủ 4 ID mới ở `AdminExamPreviewModal`, 3 ID ở `PricingPlansModal` và 3 ID phân trang ở `AdminPaymentsTab`).
   - Toàn bộ 17 tệp Python sửa đổi qua `python -m py_compile` sạch lỗi cú pháp.
2. **Điểm UX nhỏ cần lưu ý ở `dacdf76` (`PricingPlansModal.tsx:188`):** Khi tính `pendingVoucherCode = (appliedVoucher?.code || voucherInput.trim().toUpperCase()) || undefined`, nếu người dùng lỡ gõ một mã sai (đã hiện lỗi khi bấm *Áp dụng*, `appliedVoucher = null`) nhưng không bấm nút Xóa mà bấm thẳng *Chọn mua*, `voucherInput` vẫn bị gửi vào `/orders/create` gây lỗi `404` nếu chưa xóa ô nhập. Nên chỉnh nhẹ sau này thành chỉ gửi `appliedVoucher?.code` (hoặc yêu cầu xóa mã lỗi).
3. **Sau khi merge:** Cần đồng bộ các `data-testid` mới (`admin-exam-preview-*`, `pricing-voucher-*`, `admin-orders-*`) lên bộ checklist Google Sheet cho Cường & Hân kiểm thử.

### 5.1 Rà soát toàn bộ các nhánh & commit chưa merge trên toàn Repository *(tính đến `07/12/2026`)*

Kiểm tra toàn bộ nhánh local, nhánh remote (`origin/*`) và `git stash list` (rỗng) so với `main` / `develop` (`2cb4c7c`):

| Nhánh | Số commit chưa merge vào `main` | Độ trễ so với `main` | Tác giả / Ngày commit cuối | Kết luận & Khuyến nghị xử lý |
| :--- | :---: | :---: | :--- | :--- |
| `origin/feature/upload-from-nguyentann-20261030` | `15` non-merge commits (`6b067b6` → `bd756a2`) + merge `f299903` | `0` *(đã merge `2cb4c7c`)* | **VanTan080405** (`07/12/2026`) | **Đã merge fast-forward vào `develop` & chuẩn hóa đưa lên `main`** (`45` tệp, `+4.202 / -1.359` dòng). |
| `feature/be-auth-ai-service` & `origin/feature/be-auth-ai-service` | `1` commit (`0c458c3`) | `main` đi trước **`556`** commits | **Anh Vu** (`30/10/2026`) | **Đã lỗi thời / được thay thế hoàn toàn trên `main`** (`services/auth-service` & `services/ai-service` hiện tại đã mở rộng >`14.000` dòng và đã bao gồm JWT, CORS, fallback `gemini-3.8-flash`). **Không merge; nên xóa nhánh.** |
| `origin/feature/fe-auth-login-register` | `1` commit (`c9e9f9e`) | `main` đi trước **`516`** commits | **Han-gif156** (`09/11/2026`) | **Đã lỗi thời / được thay thế trên `main`** (`[SCRUM-63]` thuộc UI Cyber Dark + `Header.tsx` cũ; `main` đã chuyển sang `TopHeader.tsx`, bộ theme 4 mùa và đã có `generationStep` 3 bước trong `AIGenerationScreen.tsx`). **Không merge; nên xóa nhánh.** |
| Tất cả nhánh còn lại (`develop`, `origin/develop`, `origin/main`, `master`, `pr-1`, `origin/frontend`, `origin/feature/auth-multi-role-token-refresh`, `origin/feature/database-architecture`, `origin/feature/exam-service`, local `feature/upload-from-nguyentann-20261030`) | **`0`** | Đã merge / tụt hậu `347–557` commits | `27/10` → `05/12/2026` | Không còn commit nào chưa merge vào `main`; các nhánh feature/master cũ đã hoàn tất merge, có thể dọn xóa cho gọn repo. |
