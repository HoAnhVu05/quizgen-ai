# BÁO CÁO TIẾN ĐỘ THỰC TẬP HẰNG NGÀY

**Họ và tên sinh viên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Trường:** Đại học Giao thông vận tải TP.HCM (UTH)  
**Ngày thực hiện:** 04/12/2026  
**Dự án:** QuizGen AI – Nền tảng Biên soạn & Quản lý Đề thi Thông minh  
**Mã nhiệm vụ Jira:** [SCRUM-210], [SCRUM-197]  
**Nhánh làm việc (Git Branch):** `feature/upload-from-nguyentann-20261030`  

---

## 1. Nhiệm vụ đã làm

Trong ngày làm việc hôm nay (04/12/2026), em đã tập trung hoàn thiện toàn diện hệ thống **Admin Portal**, **Trợ lý ảo Quanta Admin (Bàn tay ảo)**, **Quản lý Token – Gói cước – Cộng đồng**, và **chuẩn hóa 100% dữ liệu thật** trên các màn hình quản trị:

### 1.1. Tách biệt & Nâng cấp Quanta Admin Copilot + Đồng bộ Kiến trúc Bàn tay ảo (`virtual_hands`)
- Gỡ bỏ hoàn toàn nút và modal `Admin AI Analyst` cũ (`[SCRUM-197]`) tại `AdminOverviewTab.tsx` và `AdminGlobalFilterBar.tsx`.
- Xây dựng hoàn chỉnh cụm `AdminQuantaCopilot` (`src/components/admin/copilot/AdminQuantaCopilot.tsx`, `useAdminQuantaChat.ts`, `quantaAdminExecutor.ts`, `services/admin-service/src/routers/admin_quanta_agent.py`):
  + Dùng chung thanh nhập `CopilotInputBar` và giao diện tương đồng với Quanta bên Giảng viên.
  + Hỗ trợ tra cứu người dùng bán phần (`partial user matching`), cấp gói trực quan, điều khiển Bàn tay ảo trên toàn bộ các tab Admin (`users`, `payments`, `support`, `forum`, `qgroups`, `exams`, `library`).
- **Tự động hóa A–Z xử lý Phiếu hỗ trợ (`support-service` + `admin_quanta_agent.py`):**
  + Cho phép Quanta Admin tự mở lại tạm thời ticket nếu đang đóng, chèn phản hồi với vai trò `SUPPORT_STAFF` vào `support.db` và chuyển trạng thái `RESOLVED`, đồng bộ cập nhật trên UI `AdminSupportTab.tsx` (kiểm thử E2E thành công, xác nhận `SUPPORT_STAFF` message và `alreadyExecuted: True`).

### 1.2. Đưa Diễn đàn & Q-Group lên Admin Portal (Gộp 1 mục 2 tab) + Tích hợp Bàn tay ảo Server-side
- Xây dựng router quản trị cộng đồng `services/admin-service/src/routers/community_admin.py` cùng 2 màn hình quản trị đầy đủ `src/components/admin/AdminForumTab.tsx` và `src/components/admin/AdminQGroupTab.tsx`.
- Gộp mục Diễn đàn và Q-Group trên Sidebar thành **1 mục "Diễn đàn & Q-Group"** với **2 tab chuyển đổi** bên trong (`AdminCommunityTab.tsx`), đăng ký đầy đủ `data-testid` vào `src/config/quantaUIAddressMap.json`.
- Khắc phục triệt để lỗi Bàn tay ảo báo thất bại khi tạo/xóa/khóa/nhắn tin trên Diễn đàn & Q-Group:
  + Thực thi trực tiếp các thao tác vào dữ liệu thật (`qgroups.json`, `forum_posts.json`) và `AdminAuditLogDB` ngay phía backend qua `admin_quanta_agent.py`.
  + Cập nhật cơ chế tự kiểm tra trạng thái hoàn tất trên client (`quantaAdminExecutor.ts` và `useAdminQuantaChat.ts`), đạt **6/6 ca kiểm thử E2E** (`create_qgroup`, `qgroup_message`, `moderate_qgroup lock/delete`, `create_forum_post`, `moderate_forum delete`).

### 1.3. Liên kết Gói cước & Hệ thống Token (Single Source of Truth) + Chống vượt hạn mức
- Triển khai ghi nhận token LLM/RAG thực tế vào `ai.db` (`ai_token_usage_logs`), khóa cứng khi vượt hạn mức và hiển thị modal nâng cấp cho Giảng viên (`TokenQuotaExceededModal.tsx`, `services/ai-service/src/token_quota.py`).
- Liên kết trực tiếp `token_limit` của từng gói cước từ `payment.db` làm nguồn dữ liệu duy nhất cho màn hình **Token hệ thống** (`AdminSystemTokenSection.tsx` & `token_management.py`), bỏ phần chỉnh token tách rời ở màn hình Token để gom đồng bộ vào biểu mẫu **Tạo / Chỉnh sửa Gói cước** (`AdminPaymentsTab.tsx` & `AdminPortalScreen.tsx`).

### 1.4. Khắc phục các lỗi Giao diện & Trải nghiệm người dùng trên Admin
- Sửa lỗi icon kính lúp đè lên chữ placeholder trong thanh tìm kiếm (lớp Tailwind không hợp lệ `pl-8.5` → `pl-9`) trên cả 7 tab Admin (`AdminForumTab`, `AdminQGroupTab`, `AdminExamsTab`, `AdminLibraryTab`, `AdminPaymentsTab`, `AdminSupportTab`, `AdminUsersTab`).
- Sửa lỗi Modal Tạo / Chỉnh sửa Gói cước bị tràn chiều cao màn hình và không cuộn được bằng bố cục `max-h-[90vh] flex flex-col` với tiêu đề/chân modal cố định và phần thân cuộn độc lập (`AdminPortalScreen.tsx`, `AdminPaymentsTab.tsx`).

### 1.5. Rà soát & Loại bỏ Dứt Điểm toàn bộ Dữ liệu Hardcode / Ước lượng / Fallback tĩnh trên Admin
- **NOC Tiến trình nền (`services/admin-service/src/routers/theme_pipelines.py`, `src/components/admin/AdminPipelineTab.tsx`):**
  + Loại bỏ các giá trị viết cứng `"285 trang/s"`, `"32 chunks/s"`, `"chaptersCount": 4`, `"elapsedSeconds": 16`, `"1.6s/câu"` và fallback `"Giảng viên UTH"` / `"lecturer@ut.edu.vn"`.
  + Đo `avgParsingVelocity` và `avgEmbeddingVelocity` từ trang/chunk chia cho thời gian thực đo giữa `created_at` và `updated_at` / `vector_indexes.indexed_at`; đọc trực tiếp các tác vụ sinh câu hỏi từ `ai.db` (`generation_jobs`).
- **Tuân thủ đề thi, Health `8006` & Audit IP (`services/admin-service/src/routers/monitoring_audit.py`, `admin_ai_analyst.py`, `src/components/admin/AdminExamsTab.tsx`):**
  + Cổng `8006` đo thời gian kiểm tra DB thực tế thay cho `0.5ms`; `POST /audit/logs` ghi IP thật từ request thay cho `"127.0.0.1 (Client)"`.
  + `/exams/compliance`: bỏ cứng `"Hội đồng Khảo thí UTH"`, `"status": "compliant"`, `"2025 - 2026"`, mặc định `4` mã đề / `25` câu / `'Khoa CNTT'`; thay bằng đếm từ `exam_variants`, người tạo thật từ `auth.db`, trạng thái đánh giá thực (`compliant` / `review_needed` / `draft`) và năm học tính động.
- **Bộ lọc Tổng quan, Token hệ thống, RBAC, Doanh thu & Hỗ trợ:**
  + `analytics_power.py`: áp dụng bộ lọc `range` (`7d`/`30d`/`12m`/`all`) và `department` đồng nhất cho toàn bộ KPI tổng quan.
  + `token_management.py`: bỏ công thức ước lượng token cho bản ghi cũ, chỉ cộng token ghi nhận thực tế trong `generation_jobs`, `ai_token_usage_logs` và `rag.db`.
  + `AdminRbacTab.tsx`: 3 thẻ tổng quan Giảng viên / Trưởng bộ môn / Admin hiển thị động theo `Live RBAC Matrix` trong `admin.db` và số lượng Microservices trực tuyến thật từ `/admin/services/health` (thay cho text tĩnh cũ).
  + `AdminRevenueBreakdown.tsx` & `AdminSupportTab.tsx`: hiển thị `cancel_reason` thật của đơn hủy và chỉ render chip OS / Browser / Resolution khi `error_context_json` có dữ liệu thật.

---

## 2. Khó khăn và giải pháp

### 2.1. Bàn tay ảo Admin báo "Chưa hoàn tất" dù thao tác tạo/xóa đã diễn ra
- **Mô tả vấn đề:** Khi Quanta Admin thực thi tác vụ trên tab **Diễn đàn & Q-Group** hoặc **Hỗ trợ kỹ thuật**, DOM trên giao diện cập nhật chậm hơn hoặc thiếu xác nhận trạng thái từ backend, khiến lớp `useAdminQuantaChat.ts` / `quantaAdminExecutor.ts` đánh cờ lỗi thực thi (`Lỗi thực thi`) dù nhóm hoặc bài viết đã được tạo.
- **Giải pháp:** Chuyển bước ghi dữ liệu cốt lõi (`create_qgroup`, `qgroup_message`, `moderate_qgroup`, `create_forum_post`, `moderate_forum`, `reply_support_ticket`) sang thực thi trực tiếp phía backend trước khi trả action điều hướng về UI, kết hợp cờ xác nhận `alreadyExecuted` và kiểm tra tự phục hồi trên client.

### 2.2. Các chỉ số kỹ thuật trên NOC, Tuân thủ Đề thi & Thẻ RBAC bị lệch với thực tế DB
- **Mô tả vấn đề:** Một số màn hình Admin như NOC (`AdminPipelineTab`), Kiểm toán Đề thi (`AdminExamsTab`) và 3 thẻ giới thiệu đầu trang `AdminRbacTab` vẫn giữ giá trị fallback tĩnh từ giai đoạn đầu (`285 trang/s`, `32 chunks/s`, `4` mã đề, `7 Microservices (Ports 8000–8006)` trong khi hệ thống hiện chạy 9 cổng `8000–8008`), đồng thời bộ lọc thời gian `7d`/`30d` trên Tổng quan chưa lọc KPI tổng.
- **Giải pháp:** Kết nối trực tiếp các truy vấn sang `ai.db` (`generation_jobs`), `rag.db` (`vector_indexes`), `exam.db` (`exam_variants`) và `/admin/rbac/matrix` + `/admin/services/health`, đồng thời thống nhất hàm lọc `_in_range` và `_match_user` trong `analytics_power.py`.

---

## 3. Minh chứng Git & Kết quả kiểm chứng

### 3.1. Danh sách Cam kết Git đã đẩy trong ngày (nhánh `feature/upload-from-nguyentann-20261030`)
1. `37d8306` *(09:57)* — `[SCRUM-197] Permanently remove Admin AI Analyst button and modal`
2. `1a0459c` *(10:19)* — `[SCRUM-210] Isolate Admin Quanta Copilot with full Admin autonomy & visual SVG pointer`
3. `1b88e8f` *(10:21)* — `[SCRUM-210] Support partial user matching and grant-plan visual fallback`
4. `f36f3f5` *(10:35)* — `[SCRUM-210] Match Admin Quanta UI & ReAct virtual_hands architecture to Lecturer side`
5. `93d3f1c` *(10:42)* — `[SCRUM-210] Reuse CopilotInputBar and full Lecturer Quanta header parity in AdminQuantaCopilot`
6. `14dd280` *(10:56)* — `[SCRUM-210] Fix Admin Quanta support ticket reply & DOM Virtual Hands flow`
7. `6bdb8cd` *(11:03)* — `[SCRUM-210] Autonomous A-Z support ticket planning, Admin reply and status update`
8. `cb4fe11` *(11:18)* — `[SCRUM-210] Real LLM/RAG token accounting, hard quota lock & Lecturer upgrade tip modal`
9. `6f9bee1` *(11:30)* — `[SCRUM-210] Expose Admin Forum & Q-Group in left sidebar with full management power`
10. `e8a0d36` *(11:43)* — `[SCRUM-210] Link Plan token_limit as single source of truth & combine Community sidebar into 2-tab Admin screen`

### 3.2. Các thay đổi hoàn thiện tiếp nối trong phiên chiều (chờ commit)
- Các file đã sửa và kiểm chứng sạch:
  + **Backend:** `services/admin-service/src/routers/` (`admin_ai_analyst.py`, `admin_quanta_agent.py`, `analytics_power.py`, `community_admin.py`, `monitoring_audit.py`, `theme_pipelines.py`, `token_management.py`), `services/support-service/src/` (`main.py`, `schemas.py`).
  + **Frontend:** `src/components/AdminPortalScreen.tsx`, `src/components/admin/` (`AdminExamsTab.tsx`, `AdminForumTab.tsx`, `AdminLibraryTab.tsx`, `AdminPaymentsTab.tsx`, `AdminPipelineTab.tsx`, `AdminQGroupTab.tsx`, `AdminRbacTab.tsx`, `AdminRevenueBreakdown.tsx`, `AdminSupportTab.tsx`, `AdminUsersTab.tsx`, `copilot/useAdminQuantaChat.ts`), `src/services/quantaAdminExecutor.ts`.

### 3.3. Kết quả kiểm chứng sau chỉnh sửa cuối
- `npm run check:ui-map`: **PASSED** (`0` lỗi; `85` zones, `1075` elements đã đăng ký, `710/710` nút & `236/236` ô nhập non-admin hợp lệ).
- `cmd /c "npx tsc --noEmit"`: **PASSED** (`0` lỗi TypeScript).
- `.venv\Scripts\python.exe -m py_compile`: **PASSED** (`0` lỗi cú pháp trên toàn bộ router Python đã sửa).
- Kiểm thử trực tiếp hàm router trên DB thực tế:
  + `/pipelines/live`: `avgParsingVelocity = 3.8 trang/s`, `avgEmbeddingVelocity = 10.6 chunks/s`, `23` tác vụ thực tế (`2` giáo trình + `21` job từ `ai.db`).
  + `/exams/compliance`: `10` đề thi từ `exam.db`, `Trường ĐH Bách Khoa - ĐHQG TP.HCM`, năm học `2026 - 2027`, trạng thái `review_needed` / giảng viên thực tế.
  + `/services/health`: cổng `8006` đo được `0.8ms`.
  + `/analytics/dashboard-charts`: phân tách đúng `range='7d'` (`0đ` doanh thu, `0` tài liệu) vs `range='all'` (`208,000đ` doanh thu, `2` tài liệu).
  + `/tokens/system-overview`: tổng thực ghi nhận `1,234,528` tokens (`1,208,577` RAG + `25,951` LLM).
