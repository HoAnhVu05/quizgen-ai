# Đặc Tả Yêu Cầu Phần Mềm — QuizGen AI (SRS v3.0)

> **Phiên bản:** `v3.0` (Cập nhật toàn diện từ bản nền [`TAI_LIEU_DAC_TA_YEU_CAU_PHAN_MEM_SRS.md`](../../TAI_LIEU_DAC_TA_YEU_CAU_PHAN_MEM_SRS.md) `v2.8`, 18/11/2026)  
> **Chuẩn áp dụng:** ISO/IEC/IEEE 29148 (phạm vi hệ thống thực tế tại nhánh `main` hiện hành).  
> **Đơn vị thực hiện:** Quality One Team (QOT) — Nhóm 1.

---

## 1. Phạm vi Hệ thống & Kiến trúc 9 Microservices (`v3.0`)

So với `SRS v2.8` (chỉ mới đặc tả tới `exam-service` cổng `8005`), phiên bản **`v3.0`** cập nhật đầy đủ **API Gateway + 8 Microservices** và các phân hệ đa phương thức / AI / quản trị đang vận hành thực tế:

| STT | Thành phần / Service | Cổng | Vai trò trong kiến trúc thực tế |
| :---: | :--- | :---: | :--- |
| **0** | **Frontend Web Client** | `3000` (dev) / Cloudflare Pages | React 18 + Vite + Tailwind + KaTeX + Desmos/GeoGebra/Circuit/MolView; quản lý địa chỉ tương tác tại `src/config/quantaUIAddressMap.json` (`86` zones, `1.099` elements) |
| **1** | **`api-gateway`** | `8000` | Single Entrypoint, Reverse Proxy (`/api/v1/*`), CORS, Rate Limit (Redis), LiveKit Huddle WebSocket/Signaling (`/ws/huddle/{room_id}`, `/huddle/*`), Admin Bridge PIN check |
| **2** | **`auth-service`** | `8001` | Đăng ký/đăng nhập Email-Password, Google OAuth 2.0, Quên mật khẩu OTP SMTP, Admin 2FA OTP Email, JWT + Refresh Token |
| **3** | **`document-service`** | `8002` | Upload PDF/DOCX OCR, tách chương/mục lục, Thư viện Giáo trình Mở, Thẩm định `HOD`, Chia sẻ Email, Diễn đàn Học thuật, Hội nhóm Q-Group & Bạn bè 1-1 |
| **4** | **`rag-service`** | `8003` | ChromaDB Vector Search, trích xuất Top-K đoạn minh chứng kèm số trang gốc & chỉ số tương đồng |
| **5** | **`ai-service`** | `8004` | Sinh câu hỏi đa loại theo Blueprint & Bloom (`gemini-2.5-flash` xoay vòng `GEMINI_API_KEYS`), Quanta Copilot Streaming (`/ai/chat/stream`), bộ nhớ ngữ cảnh & quota token (`/token-quota`) |
| **6** | **`exam-service`** | `8005` | Ngân hàng câu hỏi (`image_url`, `has_formula`, `image_caption` `[SCRUM-90]`), nhật ký duyệt, đảo `8` mã đề Fisher-Yates, xuất Word (`.docx`), PDF A4 + Phiếu tô OMR, gói zip & QTI 2.1 (Canvas/Moodle) |
| **7** | **`admin-service`** | `8006` | Tổng quan Analytics (`v_user_activity_summary`), Giám sát Pipeline, Sức khỏe 9 service, Quản lý User/Import Excel/RBAC/Revoke Session, Token Hệ thống, Kiểm duyệt nội dung, Audit Log, Giao diện mùa & Bảo trì, **AdminQuantaCopilot** |
| **8** | **`payment-service`** | `8007` | Quản lý gói (`FREE`, `PRO_MONTH`, `PRO_YEAR`, `ENTERPRISE`), tạo mã VietQR MB Bank / PayOS Open Banking, webhook idempotency (`webhook_idempotency_logs`), duyệt/từ chối đơn, gửi hóa đơn Email, thống kê VAT |
| **9** | **`support-service`** | `8008` | Phiếu hỗ trợ kỹ thuật (`tickets`), đính kèm ảnh/tệp, phản hồi hai chiều, đánh giá CSAT, Cẩm nang FAQ, gợi ý trả lời AI (`/ai/auto-suggest`) & thống kê SLA Admin |

---

## 2. Yêu cầu Chức năng Chi tiết Theo Phân hệ (Functional Requirements)

### FR-01: Xác thực, Phân quyền & Bảo mật Đa lớp (`auth-service`, `admin-service`)
- **FR-01.1:** Đăng nhập bằng tài khoản học thuật hoặc Google OAuth; tài khoản Google lần đầu phải qua popup xác nhận Họ tên/Khoa (`login-onboarding-*`).
- **FR-01.2:** Quên mật khẩu 3 bước qua OTP Gmail SMTP (`60s` đếm ngược gửi lại).
- **FR-01.3:** Tài khoản `admin` bắt buộc qua **Khiên Bảo mật 2FA** (nhập email cá nhân → nhập OTP 6 số, giới hạn 3 lần thử) trước khi vào `AdminPortalScreen`.
- **FR-01.4:** Hỗ trợ **Ma trận RBAC** cấp vai trò và cấp quyền chi tiết từng User, kèm thu hồi phiên từ xa (`revoke-session`).

### FR-02: Quản lý Giáo trình & Vector hóa RAG (`document-service`, `rag-service`)
- **FR-02.1:** Upload giáo trình PDF/DOCX, phát hiện trùng file thông minh (*Duplicate Check Modal*), xem mục lục & file gốc.
- **FR-02.2:** Chia làm 2 kho: *Giáo trình của tôi* & *Thư viện Giáo trình Mở*; hỗ trợ gửi riêng qua Email đồng nghiệp và **Đóng dấu thẩm định Trưởng Bộ môn (`head_of_department`)**.
- **FR-02.3:** Chunking ngữ nghĩa & index vào ChromaDB (`/app/data/chroma`) để phục vụ truy hồi Top-K.

### FR-03: Cấu hình Ma trận & Sinh Câu hỏi AI (`ai-service`)
- **FR-03.1:** Hỗ trợ cấu hình **Blueprint Đa phần** (*Trắc nghiệm 1 đáp án, Đúng/Sai, Điền khuyết, Tự luận*), chọn tỷ trọng 4 mức tư duy Bloom (*Nhận biết → Thông hiểu → Vận dụng → Phân tích*) và chuyên ngành khảo thí.
- **FR-03.2:** Sinh bất đồng bộ (`/generate-async`), theo dõi tiến trình và lưu lịch sử từng đợt sinh để khôi phục/xem lại.
- **FR-03.3:** Mọi lượt sinh AI & chat Quanta đều ghi log và kiểm soát theo `token_limit` của gói cước hiện tại (`/api/v1/ai/token-quota`).

### FR-04: Đối soát Minh chứng, Biên tập Đa phương thức & Xuất Đề (`exam-service`)
- **FR-04.1:** Màn hình **Bước 3 Split-View** đặt song song danh sách câu hỏi và trích đoạn trang sách gốc từ `rag-service` để giảng viên bấm Duyệt / Từ chối / Sửa hoặc yêu cầu AI sinh lại 1 câu.
- **FR-04.2:** Tích hợp **Thanh công thức LaTeX**, **PDF Snipper** (cắt trực tiếp hình vẽ/bảng biểu từ giáo trình PDF vào câu hỏi), và **Studio Vẽ Sơ đồ Đa phương thức** (Desmos, GeoGebra, Draw.io, Circuit, MolView + dán Ctrl+V).
- **FR-04.3:** Màn hình **Bước 4** hỗ trợ kho đề đã lưu, lọc Ngân hàng đề, xem trước **Tờ đề A4 + Phiếu tô OMR**, phân tích **Ma trận Bloom**, đảo tối đa **8 mã đề** (`Fisher-Yates`) và xuất `.docx`, `.pdf`, gói `.zip`, hoặc **QTI 2.1 XML** nhập thẳng Canvas/Moodle.

### FR-05: Cộng tác Học thuật Q-Group, Huddle Thoại & Diễn đàn (`document-service`, `api-gateway`)
- **FR-05.1:** Kết bạn đồng nghiệp 1-1, tạo/tham gia nhóm Q-Group bằng mã mời, đính kèm trực tiếp **Giáo trình** hoặc **Bộ đề thi** vào tin nhắn, ghim tin, tìm kho Ảnh/File/Link, tóm tắt hội thoại bằng AI.
- **FR-05.2:** Cuộc gọi thoại nhóm/1-1 **Huddle thời gian thực** qua WebSocket signaling + LiveKit, có chuông gọi đến toàn cục (`HuddleIncomingCallModal`) và thanh nổi thu nhỏ xuyên trang (`FloatingHuddleBar`).
- **FR-05.3:** **Diễn đàn Học thuật** hỗ trợ đăng bài, bình luận, thả cảm xúc, chia sẻ bài viết sang Q-Group, gắn tag & lọc.

### FR-06: Gói cước, Thanh toán VietQR & Hỗ trợ (`payment-service`, `support-service`)
- **FR-06.1:** Hiển thị bảng giá `FREE`, `PRO_MONTH`, `PRO_YEAR`, `ENTERPRISE`; tạo đơn chuyển khoản tạo mã **VietQR MB Bank / PayOS**, tự động kiểm tra trạng thái (`auto-detect`) hoặc nhận **Webhook có khóa chống trùng Idempotency**, đồng thời cho phép Admin duyệt/từ chối/cấp gói thủ công & xuất thống kê VAT.
- **FR-06.2:** Người dùng tạo **Phiếu hỗ trợ (Ticket)** đính kèm ảnh, theo dõi hội thoại với Admin, chấm điểm CSAT và tra cứu **Cẩm nang FAQ**.

### FR-07: Trợ lý Ảo Quanta AI Copilot & Bàn tay ảo UI (`ai-service`, `admin-service`)
- **FR-07.1:** **Quanta Copilot (Giảng viên)** trả lời streaming theo ngữ cảnh màn hình đang mở, nhớ ngữ cảnh dài hạn, xuất tài liệu `.docx`, và tự động điều hướng/điền/bấm chính xác trên giao diện thông qua bản đồ địa chỉ `src/config/quantaUIAddressMap.json` (`86` zones, `1.099` phần tử `data-testid`).
- **FR-07.2:** **AdminQuantaCopilot (Quản trị)** hỗ trợ tổng hợp nhanh số liệu vận hành và điều hướng trong Cổng Admin; tuân thủ phân quyền nghiêm ngặt (từ chối khi user thường hỏi dữ liệu Admin).

---

## 3. Yêu cầu Phi chức năng (Non-Functional Requirements)

1. **Hiệu năng & Concurrency:** Các thao tác REST CRUD `< 500ms`; sinh đề AI xử lý bất đồng bộ kèm retry/xoay vòng key Gemini; hỗ trợ `50` luồng đồng thời không deadlock (đã kiểm chứng bằng `scripts/[SCRUM-94]_test_db_views_and_stress.py`).
2. **Bảo mật & Tách quyền:** Không để lộ secret key trên client/repo (`Trivy Secret Exit 1`); mọi container Backend chạy **`non-root` (`USER appuser`, UID `10001`)**; kiểm soát XSS/DOM/URL (`safeStorageValue.ts`, `URL + searchParams`); xác thực mật khẩu + JWT + 2FA OTP cho Admin; quét SAST/DAST tự động qua GitHub Actions (Trivy, Bandit, npm audit, OWASP ZAP, SonarQube Cloud).
3. **Tính sẵn sàng & An toàn dữ liệu:** Auto-backup PostgreSQL (`pg_dump -Fc`) trước mỗi lần deploy + gửi off-site Telegram + Auto-rollback tag GHCR cũ nếu `/health` lỗi (`deploy/azure/deploy_vm.sh`).
4. **Tính bảo trì UI (Quanta UI Contract):** Mọi phần tử tương tác trong `src/components/` bắt buộc có `data-testid` duy nhất và đăng ký nhãn tiếng Việt rõ nghĩa tại `src/config/quantaUIAddressMap.json`, khóa cứng bằng `npm run check:ui-map` & `.githooks/pre-commit`.
