# BÁO CÁO TIẾN ĐỘ THỰC TẬP HẰNG NGÀY

**Họ và tên sinh viên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Trường:** Đại học Giao thông vận tải TP.HCM (UTH)  
**Ngày thực hiện:** 09/12/2026  
**Dự án:** QuizGen AI – Nền tảng Biên soạn & Quản lý Đề thi Thông minh  
**Mã nhiệm vụ Jira:** [SCRUM-220], [SCRUM-221]  
**Nhánh làm việc (Git Branch):** `fix/admin-infra-ui` (đã đồng bộ merge vào `develop`)

---

## 1. Nhiệm vụ đã làm

Trong ngày làm việc **09/12/2026**, em đã tập trung hoàn thiện đồng bộ **Admin Portal**, **Trợ lý ảo Quanta AI**, **Giao diện Đăng nhập / Đăng ký & Nhận diện thương hiệu**, **Hệ thống Giáo trình** và **Cộng đồng Q-Group**:

### 1.1. Sửa lỗi & Cải tiến Admin Portal (Phân trang, Biểu đồ, Hạ tầng & Quanta Admin)
- **Tinh gọn Hạ tầng & Tác vụ (`28ae9ed`):** Xóa nhãn dư thừa `HẠ TẦNG & TÁC VỤ NỀN`, tinh gọn dòng tiêu đề `Hạ tầng VM & Cụm Microservices` và gỡ nút tiến trình nền / phần frontend thừa trong [AdminSubTabBar.tsx](src/components/admin/AdminSubTabBar.tsx), [AdminPortalScreen.tsx](src/components/AdminPortalScreen.tsx), [AdminServicesTab.tsx](src/components/admin/AdminServicesTab.tsx).
- **Khắc phục lỗi Quanta Admin trả lời lạc đề & bổ sung nút Copy tin nhắn (`57fd7cb`, `f4c4733`):**
  + Chuẩn hóa lịch sử hội thoại Gemini luân phiên đúng cặp `user`/`model` để AI không trả lời lệch ngữ cảnh, đồng thời bổ sung nút **Copy** khi rê chuột vào tin nhắn người dùng trên cả Admin và Giảng viên ([CopilotMessageList.tsx](src/components/copilot/CopilotMessageList.tsx)).
  + Bổ sung hàm `_json_safe` xử lý tuần tự hóa kiểu `datetime` từ PostgreSQL trong phản hồi tool của `services/admin-service/src/routers/admin_quanta_agent.py` trước khi gửi sang Gemini API, tránh lỗi crash `Object of type datetime is not JSON serializable`.
- **Phân trang dùng chung 10 dòng/trang cho 6 bảng Admin (`7f20fcb`):**
  + Tạo component dùng chung [AdminPaginationBar.tsx](src/components/admin/AdminPaginationBar.tsx) (mặc định **10 dòng/trang**, hỗ trợ chọn `10 / 20 / 50`, nút `Trước / Sau`, tự reset về trang 1 khi đổi bộ lọc/từ khóa).
  + Áp dụng đồng bộ cho 6 bảng: Theo dõi Token từng tài khoản (`AdminSystemTokenSection.tsx`), Ma trận tác vụ thời gian thực (`AdminPipelineTab.tsx`), Người dùng hệ thống (`AdminUsersTab.tsx`), Nhật ký an ninh (`AdminAuditTab.tsx`), Danh sách bộ đề (`AdminExamsTab.tsx`), Quản lý giáo trình (`AdminLibraryTab.tsx`).
- **Đổi vị trí & căn tràn 2 biểu đồ Tổng quan (`8c9d2cd`, `0f2db51`):**
  + Đưa **Heatmap Tần suất Hoạt động** lên trên và **Biểu đồ Xu hướng Hoạt động Hệ thống** xuống dưới trong [AdminExecutiveCharts.tsx](src/components/admin/AdminExecutiveCharts.tsx).
  + Mở rộng `viewBox` (`760 × 380`), bỏ giới hạn chiều cao gây co hẹp SVG và đưa nhãn trục X vào trực tiếp bên trong SVG để biểu đồ dãn tràn đều 4 phía.

### 1.2. Chuẩn hóa Bộ lọc Giáo trình & Giao diện Thẻ Giáo trình (`f4df3ef`, `9f77deb`, `5db8bcb`)
- Bỏ huy hiệu phê duyệt HOD, tinh gọn các nút thao tác thẻ giáo trình (trích đoạn, file gốc, chia sẻ, dùng sinh đề) và ẩn các nhãn phân loại dư thừa ở mục giáo trình cá nhân ([MyTextbooksTab.tsx](src/components/textbook/MyTextbooksTab.tsx)).
- Chuẩn hóa bộ lọc Trường trong [universityUtils.ts](src/components/textbook/universityUtils.ts) và `metadata_extractor.py`: loại bỏ các tiêu đề nhiễu (ví dụ `"ĐẠI HỌC VÀ KHẢO THÍ CHUẨN HÓA"`), chỉ giữ tên trường đại học/học viện hợp lệ và gom các tài liệu chưa rõ trường vào mục **Khác**.

### 1.3. Tái thiết kế Toàn diện Đăng nhập / Đăng ký, Điều hướng & Nền Tết 2D
- **Click Logo/Tên để về Trang chủ (`ff533b0`):** Cho phép bấm vào logo hoặc chữ `QuizGen AI` trên [Sidebar.tsx](src/components/Sidebar.tsx) để quay về trang chủ tương ứng của Admin (`admin_portal/overview`) và Giảng viên (`dashboard`).
- **Bố cục 2 cột bằng nhau cho Đăng nhập & Đăng ký (`fff0141` → `286b13b`):**
  + Xây dựng [AuthShowcasePanel.tsx](src/components/auth/AuthShowcasePanel.tsx) bên trái gồm 5 slide giới thiệu tính năng web kèm **5 ảnh minh họa riêng** (`public/showcase/*.jpg`), hiệu ứng **lướt ngang mượt mà (`translateX`)** theo chu kỳ **5 giây** (hỗ trợ vuốt chạm trên mobile và 5 dấu chấm điều hướng).
  + Giữ nguyên logic form Đăng nhập/Đăng ký ở cột phải, đưa logo & tên `QuizGen AI` vào trong thẻ, xóa chữ/thanh màu thừa bên ngoài, dãn đều nội dung theo chiều cao cột trái, thêm nền gợn sóng nhẹ (`AuthSeasonalCardWave`) và đồng bộ màu nút bấm + ô nhập liệu theo từng mùa tại [LoginScreen.tsx](src/components/LoginScreen.tsx) & [RegisterScreen.tsx](src/components/RegisterScreen.tsx).
  + Tối ưu responsive trên điện thoại (`69dc867`).
- **Thay nền Chủ đề Tết sang tranh 2D sắc nét (`a283519`):** Thay `public/themes/spring.jpg` bằng minh họa 2D phẳng sắc nét, không mờ nhòe trên toàn bộ giao diện Tết.

### 1.4. Thay Logo Web mới & Hệ thống Tùy biến Logo Web / Quanta AI từ A–Z trong Admin
- **Cập nhật bộ Logo & Favicon mới (`d4e30bf`, `8958968`):** Tạo [logo.png](public/logo.png), [favicon.png](public/favicon.png), [favicon.ico](public/favicon.ico) nền trong suốt, bỏ viền khung ngoài và phóng to biểu tượng chữ Q sắc nét.
- **Tùy biến Logo Web & Logo Quanta trong Admin (`8bd132b`, `2df3088`, `b12cbd2`, `0393144`):**
  + Bổ sung endpoint `PUT/POST /theme/branding` và mở rộng `GET /theme/current` trong `services/admin-service/src/routers/theme_pipelines.py` & `shared.py` để lưu `brandLogoUrl`, `quantaLogoUrl` và `quantaLogoSize` (`32px–96px`) vào `admin.db`, giữ nguyên nền ảnh trong suốt PNG/SVG/WebP.
  + Tạo [AdminBrandingLogosCard.tsx](src/components/admin/AdminBrandingLogosCard.tsx) và gắn thành tab riêng **Đổi Logo Web & Logo Quanta** ngay trong popup **Giao diện Hệ thống** ([QuickThemeModal.tsx](src/components/admin/QuickThemeModal.tsx)) và [AdminThemesTab.tsx](src/components/admin/AdminThemesTab.tsx).
  + Đồng bộ A–Z qua [ThemeContext.tsx](src/context/ThemeContext.tsx) tới Đăng nhập, Đăng ký, Sidebar, Favicon trình duyệt, nút nổi [CopilotFab.tsx](src/components/copilot/CopilotFab.tsx) (kèm hiệu ứng làn sóng `animate-ping` và thanh trượt chỉnh kích cỡ `36px–88px`), [CopilotHeader.tsx](src/components/copilot/CopilotHeader.tsx), [CopilotMessageList.tsx](src/components/copilot/CopilotMessageList.tsx) và [QuantaLiveCard.tsx](src/components/copilot/QuantaLiveCard.tsx).

### 1.5. Q-Group & Trang cá nhân Giảng viên (`d168b12`, `a29e46c`, `b0c2be8`)
- **Cố định kích thước popup Thêm Đồng Nghiệp Mới (`d168b12`):** Đặt chiều cao cố định `h-[580px] max-h-[85vh]` và vùng cuộn độc lập trong [FriendModal.tsx](src/components/qgroup/FriendModal.tsx), loại bỏ hoàn toàn tình trạng nhảy kích thước/giật khung khi gõ tìm kiếm.
- **Sửa lỗi tìm kiếm tên & chặn gửi lời mời sai khi nhấn Enter (`b0c2be8`):**
  + Chặn lỗi nhấn `Enter` tự gửi lời mời kết bạn tới chuỗi không phải email (ví dụ `"tân"`) trong `FriendModal.tsx` và `useQGroupActions.ts`.
  + Mở rộng tìm kiếm từ danh bạ toàn hệ thống (`systemUsersList`) thay vì chỉ danh sách đã chat 1-1 trong [QGroupScreen.tsx](src/components/QGroupScreen.tsx); hỗ trợ tìm có dấu/không dấu theo **họ, tên lót, tên, email** và xếp hạng kết quả sát nhất lên đầu.
- **Thiết kế lại Trang cá nhân Giảng viên (`a29e46c`):** Làm mới toàn diện [PublicProfileModal.tsx](src/components/PublicProfileModal.tsx) với banner teal–navy gợn sóng, thanh tab segmented hiện đại, thẻ thông tin khoa/phòng làm việc và danh sách môn học dạng pill.

---

## 2. Khó khăn và giải pháp

### 2.1. Biểu đồ Xu hướng bị thu hẹp và chừa khoảng trống lớn hai bên
- **Mô tả vấn đề:** Thẻ `svg` của biểu đồ xu hướng dùng `max-h-48` với `viewBox` tỷ lệ rộng (`560 × 186`), làm trình duyệt thu hẹp chiều ngang SVG vào giữa trong khi dải ngày HTML bên dưới lại kéo hết `100%` chiều rộng card.
- **Giải pháp:** Gỡ giới hạn `max-h-48`, nâng `viewBox` lên `760 × 380` với lề gọn (`padLeft = 28`, `padRight = 10`) và đưa nhãn ngày trục X vào trực tiếp bên trong SVG theo tọa độ `p.x` của từng điểm dữ liệu.

### 2.2. Tìm kiếm đồng nghiệp bỏ sót giảng viên mới và nhấn Enter gửi nhầm tên thô
- **Mô tả vấn đề:** Hàm lọc `filterList` trong `QGroupScreen.tsx` trước đó chỉ lọc trên `connectedFriends` (những người đã từng chat 1-1), nên gõ `"tân"` không ra kết quả từ `systemUsersList`; đồng thời nhánh `Enter` trong `FriendModal.tsx` gọi thẳng `onSendFriendRequest()` mà không kiểm tra định dạng email.
- **Giải pháp:** Hợp nhất `allColleagueDirectory` từ `systemUsersList` + `connectedFriends`, chuẩn hóa tiếng Việt không dấu/tách token theo họ – tên lót – tên, và thêm kiểm tra email regex `/^[^\s@]+@[^\s@]+\.[^\s@]+$/` trước khi cho phép gửi lời mời.

### 2.3. Tùy biến Logo nằm ở `QuickThemeModal` thay vì chỉ trong `AdminThemesTab`
- **Mô tả vấn đề:** Khi bấm nút **Hiệu ứng** trên thanh Header của Admin Portal, hệ thống mở cửa sổ `QuickThemeModal.tsx` chứ không chuyển sang tab `AdminThemesTab.tsx`.
- **Giải pháp:** Tích hợp tab **Đổi Logo Web & Logo Quanta** vào cả `QuickThemeModal.tsx` lẫn `AdminThemesTab.tsx`, đồng bộ cùng `AdminBrandingLogosCard` và rebuild container `quizgen-admin-service` để endpoint `/theme/branding` hoạt động tức thì.

---

## 3. Minh chứng Git & Kết quả kiểm chứng

### 3.1. Kết quả kiểm chứng kỹ thuật
- `npm run check:ui-map` (`--strict-all`): **PASSED** (118 zones, 1597 phần tử trong phiên làm việc ngày 09/12, 0 lỗi trùng ID, 0 cảnh báo label).
- `npx tsc --noEmit`: **0 lỗi**.
- `npm test` (`vitest run`): **11/11 file test passed (48/48 tests)**.
- `python -m py_compile`: **0 lỗi** cho `services/admin-service/src/shared.py` và `theme_pipelines.py`; đã rebuild & khởi động lại `quizgen-admin-service` trên Docker.

### 3.2. Danh sách Commit Git ngày 09/12/2026 (nhánh `fix/admin-infra-ui` — Nguyễn Văn Tân)
1. `f4df3ef` *(09:08)* — `[SCRUM-220] feat(textbooks): remove HOD badge, compact card buttons, filter junk universities and group empty into Khac`
2. `28ae9ed` *(09:18)* — `[SCRUM-221] style(admin-infra): simplify VM header, remove section label and redundant pipeline button`
3. `57fd7cb` *(09:23)* — `[SCRUM-221] fix(quanta): fix Admin AI alternating Gemini history and enable hover copy on user messages`
4. `9f77deb` *(09:42)* — `[SCRUM-221] style(textbooks): remove classification pills from MyTextbooksTab rows`
5. `5db8bcb` *(09:46)* — `[SCRUM-221] fix(textbooks): reject non-institution headings like DAI HOC VA KHAO THI CHUAN HOA from university filter`
6. `f4c4733` *(09:55)* — `[SCRUM-221] fix(quanta-admin): sanitize Postgres datetime objects in tool responses before Gemini API call`
7. `7f20fcb` *(10:15)* — `[SCRUM-221] feat(admin): add shared pagination (10 rows/page) across 6 admin tables`
8. `8c9d2cd` *(10:36)* — `[SCRUM-221] style(admin): swap heatmap above trend chart and stretch full-width SVG axes`
9. `0f2db51` *(10:40)* — `[SCRUM-221] style(admin): expand system trend chart vertically and horizontally`
10. `ff533b0` *(10:54)* — `[SCRUM-221] feat(nav): allow clicking sidebar logo or brand text to return home`
11. `fff0141` *(11:19)* — `[SCRUM-221] feat(auth): add equal-height 2-column layout with 5-tab 3s showcase and sharper seasonal background`
12. `89efbbc` *(11:27)* — `[SCRUM-221] feat(auth): refine 2-column showcase with 5s illustrations, dot controls, and in-card brand header`
13. `0cc7464` *(11:29)* — `[SCRUM-221] style(auth): remove seasonal logo badge inside login and register cards`
14. `b226390` *(11:33)* — `[SCRUM-221] style(auth): balance vertical spacing and remove header divider inside login/register cards`
15. `4013da2` *(11:36)* — `[SCRUM-221] style(auth): replace default lecturer box with concise subtitle on register screen`
16. `69dc867` *(11:39)* — `[SCRUM-221] style(auth): optimize login, register, and showcase panel for mobile viewports`
17. `1bb60d4` *(11:41)* — `[SCRUM-221] style(auth): distribute login and register card content evenly across full height`
18. `2470527` *(12:32)* — `[SCRUM-221] feat(auth): add horizontal slide carousel and subtle wavy seasonal tint to auth cards`
19. `286b13b` *(12:37)* — `[SCRUM-221] style(auth): match submit buttons and light-tinted inputs to active season`
20. `a283519` *(12:43)* — `[SCRUM-221] style(theme): replace spring/Tet background with crisp 2D flat-vector illustration`
21. `d168b12` *(13:10)* — `[SCRUM-221] fix(qgroup): lock FriendModal dimensions to prevent resize flicker during colleague search`
22. `a29e46c` *(13:14)* — `[SCRUM-221] style(profile): redesign PublicProfileModal with refined academic layout`
23. `b0c2be8` *(13:23)* — `[SCRUM-221] fix(qgroup): validate email before friend invite and support full colleague directory token search`
24. `d4e30bf` *(14:53)* — `[SCRUM-221] style(brand): replace all web logos and favicons with new Q mark`
25. `8958968` *(14:57)* — `[SCRUM-221] style(brand): use transparent borderless logo.png and enlarge brand mark`
26. `8bd132b` *(15:30)* — `[SCRUM-221] feat(theme): allow Admin to customize transparent Web and Quanta AI logos across entire app`
27. `2df3088` *(15:40)* — `[SCRUM-221] feat(theme): add dedicated sub-tab for Web & Quanta logo customization`
28. `b12cbd2` *(15:44)* — `[SCRUM-221] feat(theme): add Web & Quanta logo customization tab inside QuickThemeModal`
29. `0393144` *(15:50)* — `[SCRUM-221] feat(copilot,theme): restore FAB ripple wave and add Quanta logo size slider`
