# BÁO CÁO TIẾN ĐỘ THỰC TẬP HẰNG NGÀY

**Họ và tên sinh viên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Trường:** Đại học Giao thông vận tải TP.HCM (UTH)  
**Ngày thực hiện:** 30/11/2026  
**Dự án:** QuizGen AI – Nền tảng Biên soạn & Quản lý Đề thi Thông minh  
**Mã nhiệm vụ Jira:** [SCRUM-159], [SCRUM-162], [SCRUM-163], [SCRUM-164]  
**Nhánh làm việc (Git Branch):** `feature/upload-from-nguyentann-20261030`  

---

## 1. Nhiệm vụ đã làm

Trong ngày làm việc hôm nay (30/11/2026), toàn bộ các nhiệm vụ trọng tâm về tinh gọn Cổng Quản Trị (Admin Portal), tối ưu hóa trải nghiệm người dùng, mở rộng thời gian phiên làm việc và bảo vệ dữ liệu biên soạn đề thi đã được hoàn thành, kiểm thử tự động đạt chuẩn và đẩy lên kho mã nguồn từ xa:

### 1.1. [SCRUM-159] Đồng Bộ Màn Hình Chờ Sinh Câu Hỏi Trợ Lý AI
- Rà soát toàn bộ chu trình sinh đề thi tự động từ giáo trình.
- Đồng bộ hóa tiêu đề trạng thái chờ sinh câu hỏi từ *"Gemini đang sinh câu hỏi..."* sang *"Quanta AI đang sinh câu hỏi..."*, đảm bảo nhận diện thương hiệu nhất quán của trợ lý sư phạm Quanta AI phục vụ riêng cho giảng viên UTH.

### 1.2. [SCRUM-162] Nâng Cấp, Tinh Gọn & Định Hình Lại Toàn Diện Cổng Quản Trị (Admin Portal)
- **Tinh gọn thanh điều hướng bên trái (Sidebar):**
  - Cắt giảm triệt để số lượng menu từ **11 mục rườm rà xuống đúng 5 mục cốt lõi**:
    1. **Tổng quan** (`overview`): Theo dõi các chỉ số KPI vận hành, tài nguyên hệ thống và cài đặt tham số toàn trường.
    2. **Người dùng & Phân quyền** (`users`): Quản lý tài khoản, vai trò (Admin, Trưởng bộ môn, Giảng viên) và cấp gói cước.
    3. **Gói cước & Doanh thu** (`payments`): Quản lý bảng giá, dòng tiền thanh toán VietQR và phê duyệt đơn hàng.
    4. **Đề thi & Giáo trình** (`exams`): Kiểm soát kho đề thi hoán vị, chuẩn đầu ra Bloom và học liệu giáo trình.
    5. **Hỗ trợ kỹ thuật** (`support`): Tiếp nhận và xử lý yêu cầu trợ giúp từ giảng viên (Helpdesk SLA trực tuyến).
- **Tích hợp 2 Modal Tiện Ích Nhanh Lên Thanh Trên Cùng (TopHeader):**
  - **Kiểm tra Sức khỏe Hệ thống (`QuickHealthModal`):** Cho phép Quản trị viên mở cửa sổ tra cứu nhanh trạng thái và độ trễ phản hồi của cụm 8 microservices (Ports 8000–8008) trực tiếp từ biểu tượng nhịp tim trên TopHeader ở bất kỳ màn hình nào.
  - **Tùy biến Giao diện & Mùa giải (`QuickThemeModal`):** Bổ sung nút bảng màu (`Palette`) trên TopHeader cho phép chuyển đổi 1-click giữa các chủ đề giao diện (Mặc định, Xuân, Hạ, Thu, Đông, Tết UTH, 30/4, 2/9, Giáng Sinh) kèm tùy chọn bật/tắt hiệu ứng hạt rơi.
- **Đơn giản hóa nội dung & loại bỏ từ ngữ sáo rỗng khoa trương:**
  - Rà soát và loại bỏ toàn bộ các biệt ngữ không phù hợp môi trường đại học (*"Cấp độ quân sự"*, *"Chỉ huy tối mật"*, *"Đối soát tối cao"*, *"Cụm 8 Microservices thực tế"*...).
  - Chuẩn hóa văn phong hành chính học thuật: 4 thẻ KPI được đặt tên chuẩn mực (*Người dùng hệ thống*, *Dịch vụ hệ thống*, *Ngân hàng câu hỏi & Đề thi*, *Bảo mật & Tài khoản*).
  - Tinh gọn bảng điều khiển tham số (*Cài đặt vận hành hệ thống*): Cổng đăng ký tài khoản, Mô hình AI mặc định, Hạn mức tải giáo trình, Chế độ giờ cao điểm khảo thí.
- **Điều hướng chéo thông minh giữa các màn hình nghiệp vụ liên quan:**
  - Bổ sung nút chuyển hướng nhanh xem *"Ma trận phân quyền (RBAC)"* ngay trên banner Người dùng và nút *"Quay lại danh sách người dùng"* trên trang RBAC.
  - Bổ sung nút liên kết *"Thư viện giáo trình"* ngay trên banner Đề thi và nút *"Quay lại Đề thi"* trên trang Thư viện.
- **Ghi nhớ trạng thái tab khi tải lại trang:** Sử dụng `sessionStorage` lưu trữ `quizgen_admin_tab`, giúp Quản trị viên không bị văng về tab Tổng quan khi bấm F5 làm mới trình duyệt.

### 1.3. [SCRUM-163] Tối Ưu Hóa Thời Gian Chờ Phiên Làm Việc (Session Inactivity Timeout)
- **Phân tích hành vi giảng viên:** Công việc biên soạn đề thi đòi hỏi đối chiếu giáo trình, suy nghĩ câu hỏi bẫy hoặc trao đổi chuyên môn, thời gian treo máy 15 phút cũ là quá ngắn, gây ức chế và làm gián đoạn công việc.
- **Mở rộng thời gian chờ lên 12 tiếng:**
  - Cập nhật biến cấu hình `INACTIVITY_TIMEOUT_MS = 12 * 60 * 60 * 1000` (12 tiếng) trong `src/App.tsx`.
  - Giúp giảng viên duy trì phiên làm việc liên tục suốt cả ngày làm việc mà không lo bị tự động đăng xuất bất ngờ.
  - Cập nhật thông điệp cảnh báo an toàn tương ứng khi hết hạn phiên làm việc 12 tiếng.

### 1.4. [SCRUM-164] Tự Động Lưu Nháp (Auto-Save) & Nút "Đăng Xuất Khỏi Tất Cả Các Thiết Bị Khác"
- **Cơ chế Tự động lưu nháp toàn bộ câu hỏi (Auto-Save Questions):**
  - Xây dựng `useEffect` phản ứng tức thì với mảng `questions` trong `src/App.tsx`, tự động đồng bộ mọi thay đổi (thêm, sửa, xóa, duyệt câu hỏi) vào `localStorage` (`quizgen_questions`, `quizgen_pending_review_questions`).
- **Lưu nháp thời gian thực khi đang gõ chỉnh sửa (In-Progress Draft):**
  - Trong `ReviewWorkspaceScreen.tsx`, thiết lập cơ chế tự động lưu nháp ngầm sau mỗi 500ms thao tác gõ (`quizgen_draft_q_<id>`).
  - **Khôi phục thông minh khi sập nguồn đột ngột:** Khi giảng viên mở lại câu hỏi đó sau sự cố mất điện hay tắt tab, hệ thống tự động nhận diện và khôi phục nguyên vẹn đoạn văn bản đang sửa dở kèm thông báo Toast: *"Đã tự động khôi phục nội dung câu hỏi Thầy/Cô đang chỉnh sửa dở dang trước đó."*
  - **Huy hiệu trực quan:** Bổ sung nhãn xanh nhấp nháy *"Tự động lưu nháp"* trên thanh công cụ Review Workspace giúp giảng viên luôn an tâm khi làm việc.
- **Nút "Đăng xuất khỏi tất cả các thiết bị khác" (Remote Session Revocation):**
  - **Backend API:** Bổ sung endpoint `POST /api/v1/auth/revoke-other-sessions` trong `services/auth-service/src/main.py`. Endpoint sẽ thu hồi toàn bộ Refresh Token của tài khoản đó trong cơ sở dữ liệu `auth.db` và đẩy vào Redis Blacklist, ngoại trừ phiên đăng nhập của thiết bị hiện tại.
  - **Giao diện người dùng:** Tích hợp mục *"Quản lý phiên đăng nhập & Thiết bị"* trong `UserProfileModal.tsx` (Tab Bảo mật) và `Sidebar.tsx`. Cho phép giảng viên chủ động bấm nút đăng xuất từ xa nếu lỡ quên đăng xuất tại máy tính phòng thi hoặc thư viện trường.

### 1.5. Kết Quả Kiểm Thử Tự Động & Đóng Gói Bản Dựng
- **Kiểm tra TypeScript (`npx tsc --noEmit`):** Đạt **0 lỗi cú pháp**.
- **Biên dịch Python (`python -m py_compile`):** 0 lỗi cú pháp trên toàn bộ microservice `auth-service`.
- **Đóng gói Vite (`npm run build`):** 2.216 modules transformed, hoàn tất thành công trong 12.02 giây.

---

## 2. Khó khăn và giải pháp

### 2.1. Khó khăn 1: Menu Admin Sidebar bị quá tải (11 mục) và nội dung chứa nhiều thuật ngữ sáo rỗng gây rối mắt
- **Mô tả vấn đề:** Ban đầu thanh menu bên trái của Quản trị viên bị nhồi nhét quá nhiều mục riêng biệt (Tổng quan, Dịch vụ, Người dùng, Thư viện, Đề thi, RBAC, Cài đặt giao diện, Doanh thu, NOC tiến trình, An ninh, Hỗ trợ), khiến giao diện dài lê thê và khó theo dõi. Nhiều tiêu đề mang ngôn ngữ quảng cáo phóng đại (*"Cấp độ quân sự"*, *"Đối soát tối cao"*), không phù hợp với chuẩn mực đại học.
- **Giải pháp:**
  1. Tinh gọn cấu trúc Sidebar về đúng **5 mục nghiệp vụ cốt lõi**: Tổng quan, Người dùng, Gói cước, Đề thi, Hỗ trợ.
  2. Đưa tính năng xem nhanh trạng thái 8 dịch vụ và chuyển đổi giao diện mùa giải lên TopHeader dưới dạng Modal Popup tra cứu nhanh.
  3. Bổ sung các liên kết chuyển đổi ngữ cảnh tự nhiên (Users ↔ RBAC, Exams ↔ Library) giúp loại bỏ các trang menu thừa mà vẫn đảm bảo đầy đủ 100% tính năng.
  4. Chuẩn hóa toàn bộ câu chữ sang phong cách hành chính sư phạm trang nhã.

### 2.2. Khó khăn 2: Thời gian chờ 15 phút gây mất phiên và nguy cơ mất dữ liệu khi giảng viên tạm dừng soạn đề
- **Mô tả vấn đề:** Cấu hình `INACTIVITY_TIMEOUT_MS = 15 * 60 * 1000` được thiết lập theo quy chuẩn ngân hàng khắt khe. Tuy nhiên với ứng dụng giáo dục biên soạn đề thi, giảng viên thường xuyên phải mở tài liệu đối chiếu, suy nghĩ câu hỏi hoặc trao đổi với đồng nghiệp 15–20 phút. Khi quay lại máy tính, phiên đăng nhập bị hủy và nếu giảng viên đang sửa dở câu hỏi chưa kịp bấm Lưu thì đoạn văn bản bị mất trắng.
- **Giải pháp:**
  1. Nâng thời gian timeout lên **12 tiếng**, đảm bảo giảng viên thoải mái treo máy làm việc suốt ngày dài mà không bị ngắt quãng.
  2. Bổ sung cơ chế tự động lưu nháp liên tục (Auto-Save) cả ở cấp độ danh sách bộ đề (`questions`) và cấp độ từng câu hỏi đang mở chỉnh sửa (`quizgen_draft_q_<id>`).
  3. Thiết lập cơ chế tự động phát hiện và khôi phục bản nháp khi mở lại câu hỏi, triệt tiêu hoàn toàn nguy cơ mất dữ liệu bài thi.

### 2.3. Khó khăn 3: Quản lý phiên đăng nhập và thu hồi token từ xa khi giảng viên quên đăng xuất ở máy trường
- **Mô tả vấn đề:** Sau khi tăng thời gian phiên làm việc lên 12 tiếng, nảy sinh rủi ro nếu giảng viên đăng nhập tại máy tính công cộng (phòng máy thi, thư viện trường) rồi ra về mà quên bấm đăng xuất thì tài khoản vẫn duy trì đăng nhập trên máy đó.
- **Giải pháp:**
  1. Xây dựng endpoint backend `POST /api/v1/auth/revoke-other-sessions` cho phép thu hồi hàng loạt token cũ của tài khoản trong CSDL và Redis Blacklist.
  2. Bổ sung nút *"Đăng xuất khỏi tất cả các thiết bị khác"* trong phần Cài đặt tài khoản (Tab Bảo mật). Khi giảng viên về nhà mở máy tính cá nhân và bấm nút này, phiên tại máy tính trường lập tức bị vô hiệu hóa an toàn, bảo vệ tối đa dữ liệu đề thi mật.

---

## 3. Minh chứng Git kèm 2 ảnh minh chứng

### 3.1. Danh sách Cam kết Git (Git Commits) trên nhánh `feature/upload-from-nguyentann-20261030`
1. **Commit `44c7f4b`**: `[SCRUM-164] feat(exam,auth): tu dong luu nhap de thi va bo sung nut dang xuat khoi tat ca cac thiet bi khac`
2. **Commit `bd216d6`**: `[SCRUM-163] feat(auth): tang thoi gian cho khong hoat dong tu 15 phut len 12 tieng`
3. **Commit `dd368e7`**: `[SCRUM-162] refactor(admin): tinh gon menu ben trai 5 muc, tich hop suc khoe va giao dien len topheader, don gian hoa van ban he thong`
4. **Commit `1b82dd1`**: `[SCRUM-159] fix(aigen): dong bo tieu de man hinh cho thanh Quanta AI dang sinh cau hoi`

### 3.2. Ảnh minh chứng 1: Kiến Trúc Tinh Gọn Admin Portal & Cơ Chế Tự Động Lưu Nháp, Thu Hồi Phiên Từ Xa
*(Minh chứng kiến trúc Cổng Quản trị Admin Portal tinh gọn 5 mục cốt lõi, tích hợp 2 Modal TopHeader kiểm tra sức khỏe và đổi theme mùa giải, cơ chế Auto-Save tiến trình soạn đề thời gian thực và API thu hồi phiên từ xa)*

![Kiến Trúc Tinh Gọn Admin Portal & Cơ Chế Tự Động Lưu Nháp](minh_chung_tinh_gon_admin_portal_30112026.png)

### 3.3. Ảnh minh chứng 2: Kết Quả Kiểm Thử Tự Động, Đóng Gói Vite & Lịch Sử Git Commits
*(Minh chứng kiểm thử TypeScript đạt 0 lỗi, biên dịch Python 0 lỗi cú pháp, đóng gói Vite thành công trong 12s, trạng thái 8 microservices Ports 8000–8008 trực tuyến và 4 commits Git chuẩn [SCRUM-xx])*

![Kết Quả Kiểm Thử Tự Động & Lịch Sử Git Commits](minh_chung_kiem_thu_va_build_30112026.png)
