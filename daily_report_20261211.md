# BÁO CÁO TIẾN ĐỘ THỰC TẬP HẰNG NGÀY

**Họ và tên sinh viên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Trường:** Đại học Giao thông vận tải TP.HCM (UTH)  
**Ngày thực hiện:** 11/12/2026  
**Dự án:** QuizGen AI – Nền tảng Biên soạn & Quản lý Đề thi Thông minh  
**Mã nhiệm vụ Jira:** [SCRUM-221], [SCRUM-223]  
**Nhánh làm việc (Git Branch):** `fix/admin-infra-ui` (đã đồng bộ merge vào `develop`)

---

## 1. Nhiệm vụ đã làm

Trong ngày làm việc **11/12/2026**, em đã tập trung triển khai khối lượng tính năng lớn cho hệ thống **Cổng Học sinh / Sinh viên (`Student Portal` + `student-service`)**, **Lớp học tập trong Q-Group**, **Phòng thi khóa trình duyệt kiểu SEB & Giám sát thời gian thực**, **AI duyệt minh chứng Giảng viên tự động**, cùng các nâng cấp cho **Admin Portal** và **Quanta Student AI**:

### 1.1. Sửa lỗi & Cải tiến Admin Portal và Quanta Admin
- **Đồng bộ mã nguồn & sửa lỗi múi giờ/chủ đề (`f134a7b`, `1f79008`):** Đồng bộ các commit từ `origin/develop`; chuẩn hóa định dạng ngày giờ UTC+7 và luồng kích hoạt chủ đề theo mùa từ Quanta Admin (`admin_quanta_agent.py`, `useAdminQuantaChat.ts`, `quantaAdminExecutor.ts`).
- **Tiện ích tìm kiếm & quản lý người dùng (`0c97fdd`, `ab948ff`, `56d9af4`):**
  + Bổ sung nút xóa nhanh (`X`) cho ô tìm kiếm tại `AdminForumTab.tsx` và `AdminQGroupTab.tsx`.
  + Sửa lỗi kiểu boolean `is_active` trên PostgreSQL khi Admin tạo tài khoản mới và cải thiện thông báo lỗi chi tiết (`users.py`, `AdminPortalScreen.tsx`).
  + Giữ thanh tìm kiếm và các bộ lọc vai trò/trạng thái trên cùng 1 hàng gọn gàng; hiển thị đúng vai trò `HS / SV` và thu gọn các nút thao tác trạng thái sang dạng icon-only (`6ba3989`).
- **Chuẩn hóa thực thi Quanta Admin (`b0bab21`, `9ae5cad`):** Chuẩn hóa `actionType`/`subAct` và tra cứu bài viết khi kiểm duyệt diễn đàn; thực thi `change_user_role` phía server, chuẩn hóa chữ hoa/thường vai trò và bắt buộc gọi Bàn tay ảo cho thao tác giao diện.

### 1.2. Quản lý Slide Giới thiệu Đăng nhập & Tùy biến Logo Quanta trong Admin
- **Tối ưu kích thước & hiệu ứng Logo Quanta (`5c630c8`):** Tăng kích thước mặc định khi upload logo Quanta lên `72px` (`AdminBrandingLogosCard.tsx`, `ThemeContext.tsx`) và giữ cố định kích thước vòng sóng nháy `animate-ping` ở `CopilotFab.tsx` khi người dùng kéo thanh chỉnh cỡ ảnh.
- **Quản lý Slide Giới thiệu Trang Đăng nhập/Đăng ký (`a9a23e3`, `81bdb1f`):**
  + Xây dựng `AdminAuthShowcaseCard.tsx` và `defaultShowcaseSlides.ts`, tích hợp vào `AdminThemesTab.tsx` & `QuickThemeModal.tsx` cho phép Admin thêm/sửa/xóa tab slide giới thiệu, upload ảnh/video trực tiếp (dùng raw binary upload để tránh lỗi thiếu `python-multipart` trên `admin-service`).
  + Tối ưu bố cục `QuickThemeModal.tsx` tương thích giao diện điện thoại mà vẫn giữ nguyên các thẻ mùa.

### 1.3. Đặc tả Yêu cầu, `student-service`, Luồng Đăng ký OTP / Google & AI Duyệt Minh chứng
- **Đặc tả & Khởi tạo hạ tầng (`8d76c87`, `cebc260`):**
  + Lập tài liệu đặc tả yêu cầu A–Z (`DAC_TA_YEU_CAU_TRANG_HSSV_VA_STUDENT_SERVICE.md`).
  + Tạo microservice mới `services/student-service` (`database.py`, `models.py`, routers `groups.py`, `assignments.py`, `attempts.py`, `student_ai.py`).
- **Luồng Đăng ký OTP & Google đa vai trò (`5b81c69`, `4357863`, `a11b0c9`):**
  + Tinh giản `RegisterScreen.tsx` Bước 1 (chỉ cần lấy OTP), sau khi xác thực OTP mới chọn vai trò **Giảng viên** hoặc **HS / SV**; với Giảng viên mới mở hộp nộp minh chứng và thông tin học thuật ở Bước 3.
  + Hỗ trợ đăng nhập Google lần đầu: tự mở popup chọn vai trò Giảng viên / HS-SV, cho phép dùng email cá nhân; nếu chọn Giảng viên thì nộp minh chứng và chờ duyệt mới vào hệ thống.
  + Tích hợp **Gemini AI tự động đọc, xác minh minh chứng Giảng viên** ngay khi nhận hồ sơ và tự động duyệt nếu đạt độ tin cậy (`a11b0c9`).
- **Quản lý hồ sơ chờ duyệt & Xóa vĩnh viễn trong Admin (`e324a44`, `8fd7452`, `d7ff60d`):**
  + Sửa badge trạng thái tài khoản Giảng viên đang chờ duyệt; nâng cấp `AdminLecturerProofModal.tsx` (nút con mắt) để Admin xem ảnh/file minh chứng gốc, kết quả phân tích AI và % độ tin cậy.
  + Bổ sung nút **Xóa vĩnh viễn** tài khoản đã chuyển vào Thùng rác (xóa sạch khỏi database để cho phép đăng ký lại) và sửa lỗi 500 do truy vấn nhầm bảng `email_otps`.

### 1.4. Cổng HS/SV & Tích hợp Lớp học tập (`#Kênh học tập`) vào Q-Group
- **Đồng nhất giao diện Cổng HS/SV (`5ab93a9`, `f66ae01`, `a2bf5ac`):**
  + Đồng bộ shell `StudentPortalScreen.tsx` với `Sidebar` và `TopHeader` tương tự Giảng viên; hỗ trợ chuyển vai trò sang `HS/SV` và tự chuyển hướng sang Cổng HS/SV ngay lập tức.
  + Tái sử dụng `QGroupScreen` trong Cổng HS/SV với `#Kênh học tập`, tìm kiếm/kết bạn và nhắn tin 1-1 với bạn bè/giảng viên.
- **Kênh học tập, Chia sẻ link nhóm & Chuyển đề vào nhóm lớp (`d003e3c`, `023c857`, `3a64c39`, `99ba9a3`, `1388653`, `db80feb`, `11c2088`, `0c018ce`, `66f1308`):**
  + Đưa lớp học tập HS/SV vào trực tiếp `#Kênh học tập` trong Q-Group (đặt phía trên `Tin nhắn trực tiếp`), dùng chung khung chat stream/composer của Q-Group.
  + Thu gọn nút thao tác dạng icon ở header Q-Group (`ChatHeader.tsx`) và Kho đề đã sinh; thêm nút **Chuyển vào nhóm lớp** (`AssignToStudyGroupModal.tsx`) từ Lịch sử sinh đề / Kho đề để cấu hình giờ mở, chế độ Ôn tập / Thi thử, đếm ngược giờ mở đề và hiển thị thẻ bài kiểm tra ngay trong luồng chat.
  + Bổ sung nút **Chia sẻ link nhóm** trong menu 3 chấm của nhóm, popup tham gia theo link (tự vào hoặc chờ duyệt tùy cấu hình nhóm), sửa lỗi tìm bằng mã lớp và tích hợp quản lý kênh học tập trong Admin.

### 1.5. Phòng thi SEB, Giám sát vi phạm, Bảng điểm, Thống kê & Xuất Word/PDF
- **Giao diện thi khóa trình duyệt kiểu SEB (`c8a501a`, `25f1aa1`, `5502f8e`, `d699c3d`):**
  + Xây dựng `SebExamRunnerModal.tsx` khóa fullscreen kiểu SEB khi làm bài, hỗ trợ nút **Gắn cờ** câu hỏi nổi bật, tự động bôi đỏ câu chưa làm, nút thao tác dạng icon-only và ẩn Quanta khi đang thi.
  + Sửa lỗi vòng lặp giật màn hình và tự thoát/vào fullscreen liên tục khi mở phòng thi SEB (`d699c3d`).
- **Giám sát vi phạm & Khóa bài thi tức thời (`a2df1ce`, `0d77e6d`):**
  + Phát hiện thoát web/rời tab khi thi, gửi cảnh báo tức thời về Giảng viên nắm quyền bài thi và tích lũy số lần vi phạm.
  + Khi thí sinh vi phạm **trên 2 lần**, hiển thị nút **Ổ khóa** ở cả Admin và Giảng viên để khóa bài thi của thí sinh đó ngay lập tức.
- **Tách tab Lượt nộp / Cảnh báo SEB, Thống kê biểu đồ & Xuất file (`ba08fa3`, `594f11a`, `b6473fe`, `8b21361`, `ef8843e`, `bc21336`, `699a7cd`, `2542b77`):**
  + Tích hợp quản lý bài thi, bảng điểm và giám sát SEB vào từng nhóm học tập trong Admin đồng quyền với Giảng viên.
  + Tách riêng tab **Lượt nộp bài** (kèm nút con mắt xem chi tiết bài làm) và tab **Cảnh báo SEB** ở nút máy tính; tách riêng **Tổng quan & Thống kê chi tiết** (kèm biểu đồ phân bố thang điểm và tỷ lệ đúng/sai lấy từ dữ liệu thật) ở nút biểu đồ.
  + Thi thử tự động đóng đề theo thời lượng (`giờ mở + số phút`), sửa ô nhập số phút để tùy chỉnh tự do không bị nhảy về `45`; bài ôn tập có nút đóng đề chủ động; khóa tuyệt đối hiển thị điểm phía SV khi không cho xem điểm; hỗ trợ Giảng viên xuất bảng điểm sang **Word / PDF**.

### 1.6. Quanta Student AI & Liên kết Mạng xã hội
- **Khắc phục lỗi hiển thị & ngắt câu ở Quanta Student AI (`a56f925`, `3d31928`, `c42bcda`, `5502f8e`):**
  + Sửa lỗi hiển thị Markdown/in đậm và công thức toán trong `StudentCopilot.tsx`; bổ sung chấm online xanh và căn tâm hiệu ứng sóng loang cho Quanta HS/SV.
  + Nâng `maxOutputTokens` lên `8192`, xử lý giới hạn thinking tokens, xoay vòng `GEMINI_API_KEYS` và tinh chỉnh system prompt trong `student_ai.py` để Quanta Student AI trả lời đúng trọng tâm, không bị ngắt câu giữa chừng.
- **Gắn liên kết Mạng xã hội (`af0de42`, `5f9bfa8`):** Gắn 3 icon liên kết **TikTok, Facebook, YouTube** chính thức của Quanta dạng tối giản (không nền, không viền) ở phía dưới menu bên trái cho cả Giảng viên và Sinh viên.
- **Chỉnh bố cục Modal Xem hồ sơ người dùng khác (`a770239`):** Sửa lỗi chữ đè lên ảnh bìa và các nút/nhãn chen chúc trong `PublicProfileModal.tsx` để hiển thị cân đối, rõ ràng.

---

## 2. Khó khăn và giải pháp

### 2.1. Crash `admin-service` khi upload media slide giới thiệu (`81bdb1f`)
- **Mô tả vấn đề:** Endpoint upload media dùng `UploadFile` của FastAPI yêu cầu thư viện `python-multipart` chưa có trong image container `admin-service` đang chạy, dẫn đến crash khi khởi động hoặc gọi API upload.
- **Giải pháp:** Chuyển endpoint sang nhận raw binary stream trực tiếp từ `Request` kèm header metadata tên file/content-type, loại bỏ phụ thuộc `python-multipart`.

### 2.2. Lỗi `422` và React Error `#31` khi chuyển đề vào nhóm lớp & mở đề thi (`0c018ce`, `88e3ae8`)
- **Mô tả vấn đề:** Payload gửi từ `AssignToStudyGroupModal.tsx` lệch kiểu dữ liệu schema Pydantic ở `/api/v1/student/assignments` gây lỗi `422`, đồng thời một số câu hỏi lưu option dạng object `{id, label, text}` làm `SebExamRunnerModal.tsx` render trực tiếp object gây crash React `#31`.
- **Giải pháp:** Chuẩn hóa payload chuyển đề ở cả frontend và `assignments.py`; bổ sung helper trích xuất chuỗi hiển thị an toàn từ cả option dạng `string` lẫn `{id, label, text}` trong `attempts.py` và `SebExamRunnerModal.tsx`.

### 2.3. Vòng lặp giật màn hình khi thi SEB (`d699c3d`)
- **Mô tả vấn đề:** Sự kiện `fullscreenchange`, `blur` và `visibilitychange` kích hoạt chồng chéo khi trình duyệt chuyển vào chế độ toàn màn hình, gây tự động thoát rồi vào lại fullscreen liên tục.
- **Giải pháp:** Gắn trạng thái khóa chuyển tiếp (`transition grace window` / debounce) trong `SebExamRunnerModal.tsx` khi mới kích hoạt fullscreen và chỉ ghi nhận vi phạm rời màn hình thực sự sau khi đã ổn định trạng thái thi.

### 2.4. Quanta Student AI bị cắt cụt câu trả lời giữa chừng (`3d31928`, `c42bcda`)
- **Mô tả vấn đề:** Cấu hình token đầu ra mặc định quá nhỏ kết hợp phần lớn ngân sách token bị tiêu thụ vào thinking tokens khiến câu trả lời trả về bị ngắt ngang giữa câu.
- **Giải pháp:** Nâng `maxOutputTokens` lên `8192`, điều chỉnh cấu hình thinking budget, bổ sung cơ chế xoay vòng `GEMINI_API_KEYS` và tối ưu system prompt cho `student_ai.py`.

---

## 3. Minh chứng Git & Kết quả kiểm chứng

### 3.1. Kết quả kiểm chứng kỹ thuật
- `npm run check:ui-map` (`--strict-all`): **PASSED** (0 lỗi trùng ID hoặc sai cấu trúc; đã đồng bộ cập nhật `quantaUIAddressMap.json` xuyên suốt các màn hình mới).
- `npx tsc --noEmit` & `vite build` (`npm run build`): **0 lỗi**.
- Đã build và khởi chạy đồng bộ toàn bộ 10 microservice Docker (bao gồm `quizgen-student-service` mới) qua `docker compose up -d --build`.

### 3.2. Danh sách Commit Git ngày 11/12/2026 (nhánh `fix/admin-infra-ui` — Nguyễn Văn Tân)
1. `f134a7b` *(08:56)* — `[SCRUM-221] chore: sync origin/develop (SCRUM-225, SCRUM-226, video intro tab)`
2. `1f79008` *(09:12)* — `[SCRUM-223] fix(quanta-admin): fix UTC+7 date/time formatting and seasonal theme activation`
3. `0c97fdd` *(09:17)* — `[SCRUM-223] feat(admin): add quick-clear X button to Admin Forum and Q-Group search inputs`
4. `b0bab21` *(09:24)* — `[SCRUM-223] Fix Quanta Admin forum moderation actionType/subAct normalization and post lookup`
5. `ab948ff` *(09:27)* — `[SCRUM-223] Fix PostgreSQL boolean is_active on admin user creation and improve error detail`
6. `9ae5cad` *(09:31)* — `[SCRUM-223] Execute change_user_role server-side, normalize role casing, and enforce virtual hands call`
7. `5c630c8` *(09:34)* — `[SCRUM-223] Increase default uploaded Quanta logo size to 72px and keep pulse ring fixed size`
8. `a9a23e3` *(09:43)* — `[SCRUM-223] Add Admin Login Showcase tab manager, media upload, and mobile-responsive QuickThemeModal`
9. `8d76c87` *(09:46)* — `[SCRUM-223] Add Student Portal and student-service SRS and A-Z implementation plan`
10. `cebc260` *(10:08)* — `[SCRUM-223] Implement Student Portal, student-service, Lecturer Study Groups, and OTP role + proof verification`
11. `a11b0c9` *(10:15)* — `[SCRUM-223] Integrate Gemini AI automatic lecturer proof verification on registration`
12. `5b81c69` *(10:20)* — `[SCRUM-223] Simplify RegisterScreen Step 1 for all roles and move lecturer academic fields to Step 3`
13. `4357863` *(10:28)* — `[SCRUM-223] Support Google first-login Student vs Lecturer role selection, proof upload, and personal email`
14. `81bdb1f` *(10:32)* — `[SCRUM-223] Fix admin-service crash by using raw binary upload instead of python-multipart`
15. `e324a44` *(10:43)* — `[SCRUM-223] Fix pending lecturer status badge and show proof + AI confidence in user details modal`
16. `8fd7452` *(10:49)* — `[SCRUM-223] Add permanent delete from trash to remove user from database and allow re-registration`
17. `d7ff60d` *(10:54)* — `[SCRUM-223] Fix 500 error on permanent user delete (remove non-existent email_otps query)`
18. `5ab93a9` *(11:06)* — `[SCRUM-223] Unify Student Portal shell with Lecturer Sidebar and TopHeader layout`
19. `6ba3989` *(11:11)* — `[SCRUM-223] Show HS/SV role properly and compact status action buttons to icon-only`
20. `d003e3c` *(11:22)* — `[SCRUM-223] Move study groups into Q-Group #Kenh hoc tap, add assign-to-group from AI history, and live open countdown`
21. `f66ae01` *(11:26)* — `[SCRUM-223] Allow changing user role to student and auto-switch client to Student Portal immediately`
22. `56d9af4` *(11:30)* — `[SCRUM-223] Keep user search and role/status filter bars on a single row`
23. `a2bf5ac` *(11:37)* — `[SCRUM-223] Reuse QGroupScreen in Student Portal with #Kenh hoc tap, friend search, and 1-1 chat`
24. `c8a501a` *(11:44)* — `[SCRUM-223] Add SEB-locked exam runner with flagging, red unanswered highlight, icon-only controls, and live lecturer monitor`
25. `023c857` *(12:18)* — `[SCRUM-223] Use Q-Group chat stream and composer inside #Kenh hoc tap`
26. `3a64c39` *(12:31)* — `[SCRUM-223] Replace top study tabs with History button and inline assignment cards in #Kenh hoc tap chat`
27. `99ba9a3` *(12:37)* — `[SCRUM-223] Add Share Group Link in 3-dot menu and invite popup with policy-aware auto/approval join`
28. `1388653` *(12:47)* — `[SCRUM-223] Hoàn thiện quản lý Kênh học tập HS/SV trong Admin và thi SEB/tham gia link ở trang HS/SV`
29. `db80feb` *(12:51)* — `[SCRUM-223] Thu gọn nút thao tác dạng icon và thêm nút setup chuyển đề vào nhóm lớp trong Kho đề đã sinh`
30. `11c2088` *(12:59)* — `[SCRUM-223] Fix tìm và tham gia bằng mã lớp học tập HS/SV trong Q-Group và Student Portal`
31. `0c018ce` *(13:04)* — `[SCRUM-223] Fix lỗi 422 và crash React #31 khi chuyển đề vào nhóm lớp`
32. `66f1308` *(13:08)* — `[SCRUM-223] Chuyển các nút thao tác trên header Q-Group sang dạng icon-only`
33. `88e3ae8` *(13:13)* — `[SCRUM-223] Fix lỗi React #31 khi mở đề thi SEB có option dạng object {id, label, text}`
34. `25f1aa1` *(13:19)* — `[SCRUM-223] Nâng cấp giao diện phòng thi SEB và làm nổi bật nút Gắn cờ câu hỏi`
35. `ba08fa3` *(13:25)* — `[SCRUM-223] Fix bảng điểm giảng viên không hiện bài đã nộp do lệch key submissions/studentScores`
36. `5502f8e` *(13:30)* — `[SCRUM-223] Ẩn Quanta khi thi SEB, thêm chấm online + sóng loang cho Quanta HS/SV và căn tâm sóng loang khi đổi ảnh`
37. `594f11a` *(13:36)* — `[SCRUM-223] Tích hợp quản lý bài thi, bảng điểm và giám sát SEB bên trong từng nhóm học tập ở Admin`
38. `b6473fe` *(13:42)* — `[SCRUM-223] Tách riêng Lượt nộp bài (có icon xem bài làm), Cảnh báo SEB và Tổng quan thống kê đồng bộ giữa Admin và Giảng viên`
39. `8b21361` *(13:50)* — `[SCRUM-223] Tự đóng đề thi thử theo thời lượng, nút đóng đề ôn tập, khóa xem điểm tuyệt đối cho SV và xuất bảng điểm Word/PDF`
40. `ef8843e` *(13:56)* — `[SCRUM-223] Chuyển nút biểu đồ sang mở thẳng Tổng quan & Thống kê chi tiết bài kiểm tra`
41. `bc21336` *(14:01)* — `[SCRUM-223] Tách riêng hẳn Tổng quan & Thống kê cho nút biểu đồ và Lượt nộp + Cảnh báo SEB cho nút máy tính`
42. `699a7cd` *(14:06)* — `[SCRUM-223] Thêm biểu đồ phân bố thang điểm và tỷ lệ câu đúng/sai từ dữ liệu thật trong Tổng quan & Thống kê`
43. `2542b77` *(14:11)* — `[SCRUM-223] Fix ô nhập thời lượng phút làm bài tự nhảy về 45 khi xóa để sửa số tùy chọn`
44. `a2df1ce` *(14:21)* — `[SCRUM-223] Thông báo tức thời cho giảng viên khi HS/SV thoát web và nút ổ khóa bên Admin khóa bài thi khi vi phạm > 2 lần`
45. `0d77e6d` *(14:27)* — `[SCRUM-223] Hiển thị nút ổ khóa bài thi khi vi phạm SEB > 2 lần cho cả Admin và Giảng viên`
46. `d699c3d` *(14:35)* — `[SCRUM-223] Fix vòng lặp giật màn hình và tự thoát/vào fullscreen liên tục khi thi SEB`
47. `a56f925` *(14:44)* — `[SCRUM-223] Fix lỗi hiển thị Markdown/in đậm và công thức toán trong Quanta Student AI`
48. `3d31928` *(14:48)* — `[SCRUM-223] Fix Quanta Student AI bị ngắt câu giữa chừng do giới hạn maxOutputTokens và thinking tokens`
49. `af0de42` *(14:54)* — `[SCRUM-223] Gắn 3 icon liên kết TikTok, Facebook và YouTube của Quanta vào dưới menu bên trái cho Giảng viên và Sinh viên`
50. `c42bcda` *(14:59)* — `[SCRUM-223] Nâng maxOutputTokens lên 8192, xoay vòng GEMINI_API_KEYS và huấn luyện lại prompt Quanta Student AI trả lời đúng trọng tâm`
51. `5f9bfa8` *(15:03)* — `[SCRUM-223] Chuyển 3 nút mạng xã hội trên Sidebar sang icon tối giản không nền không viền`
52. `a770239` *(15:17)* — `[SCRUM-223] Chỉnh lại bố cục modal xem hồ sơ người dùng khác không bị đè chữ lên ảnh bìa và không chen chúc`
