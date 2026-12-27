# BÁO CÁO TIẾN ĐỘ THỰC TẬP HẰNG NGÀY

**Họ và tên sinh viên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Trường:** Đại học Giao thông vận tải TP.HCM (UTH)  
**Ngày thực hiện:** 18/11/2026  
**Dự án:** QuizGen AI – Nền tảng Biên soạn & Quản lý Đề thi Thông minh  
**Mã nhiệm vụ Jira:** [SCRUM-106], [SCRUM-99]  
**Nhánh làm việc (Git Branch):** `feature/upload-from-nguyentann-20261030`  

---

## 1. Nhiệm vụ đã làm

Trong ngày làm việc hôm nay (18/11/2026), toàn bộ các nhiệm vụ trọng tâm đã được triển khai, kiểm thử tự động và đẩy lên kho mã nguồn từ xa (Remote Git):

### 1.1. Nâng cấp Toàn Diện Diễn Đàn Học Thuật (Academic Forum) & Xóa Sạch 100% Dữ Liệu Mẫu
- **Loại bỏ triệt để Mock Data:** Xóa bỏ hoàn toàn mảng `DEFAULT_POSTS` (các bài đăng giả lập, lượt like và comment mẫu) trong `src/components/ForumScreen.tsx`. Đồng thời xây dựng cơ chế tự động quét và dọn sạch các khóa lưu trữ cục bộ `quizgen_academic_forum_posts` chứa bài viết mẫu cũ (`post-1`, `post-2`, `post-3`).
- **Thiết kế Academic Empty State UX:** Khi hệ thống chưa có bài viết (hoặc khi bộ lọc tìm kiếm không có kết quả), giao diện hiển thị biểu tượng sư phạm `GraduationCap` trang nhã, thông điệp kêu gọi chia sẻ tri thức và nút bấm nhanh **"Tạo Bài Viết Ngay"** (tự động focus và cuộn màn hình lên khung soạn thảo).
- **Xây dựng Backend Persistence tập trung:**
  + Tạo cấu trúc lưu trữ tập trung đa tài khoản `services/document-service/data/forum_posts.json` và thư mục tệp đính kèm `forum_attachments/` trên `document-service` (Port 8002).
  + Định tuyến thông suốt qua `api-gateway` (Port 8000) với tiền tố `/api/v1/forum` và `/api/v1/documents/forum`.
  + Cung cấp trọn bộ 10 RESTful API endpoints: Tạo bài viết, Sửa bài, Xóa bài, Toggle Like (ngăn chặn spam like theo email), Toggle Bookmark bài viết yêu thích, Thêm/Xóa bình luận, Tìm kiếm từ khóa full-text/tag/khoa, và API Upload nhận tệp đính kèm (`.pdf`, `.docx`, `.zip`) lưu trên server thực tế.
- **Hệ thống 4 Tabs phân loại bài viết:** Cung cấp thanh chuyển Tab nhanh gồm: *"Tất cả bài viết"*, *"Bài viết của tôi"*, *"Đã lưu"* và *"Nội bộ Khoa"*.
- **Tối ưu hiển thị ảnh đính kèm (Full Dimensions & Natural Aspect Ratio):**
  + Khắc phục hoàn toàn hiện tượng ảnh bị cắt xén (clipping) do thuộc tính cố định `max-h-96 object-cover`.
  + Nâng cấp sang `w-full h-auto object-contain max-h-[85vh]` tự động thích ứng với mọi tỷ lệ khung hình thực tế (ảnh ngang, ảnh vuông, tài liệu A4 / CV khổ dọc) mà không làm mất bất kỳ chi tiết nào.
  + Bổ sung ô xem trước ảnh (Thumbnail Tray) trong khay soạn thảo trước khi đăng.
  + Tích hợp Lightbox Modal phóng to ảnh toàn màn hình với kích thước mở rộng `max-w-5xl` kèm nút *"Tải ảnh gốc về"*.
- **Trình phát YouTube Responsive 16:9:** Tự động trích xuất YouTube Video ID và nhúng iframe responsive trực tiếp trong bài đăng thay vì chỉ để thẻ link thô.

### 1.2. Khắc phục Lỗi Nút "In Trực Tiếp Tờ Đề Này" & Đính Kèm Phiếu Làm Bài OMR Chuẩn Khảo Thí
- **Loại bỏ cơ chế iframe ẩn zero-size:** Xóa bỏ hoàn toàn mã tạo iframe `width: 0, height: 0` vốn là nguyên nhân chính khiến trình duyệt Chrome và Microsoft Edge render cửa sổ xem trước bản in (Print Preview) bị **trắng tinh / không hiển thị nội dung**.
- **Cơ chế Native Print Isolation chuyên dụng:**
  + Sử dụng class `quizgen-printing-exam` gán vào `document.body` khi nhấn nút in, kết hợp với bộ quy tắc in `@media print` trong `src/index.css`.
  + Ẩn triệt để 100% các thành phần giao diện lặt vặt (thanh Sidebar, TopHeader, ô tìm kiếm Raycast Spotlight, các nút thao tác, nút Quanta AI FAB kéo thả, thông báo toast).
  + Định vị khung `#printable-exam-paper` chiếm 100% trang in A4 Portrait (`margin: 10mm 12mm 12mm 12mm`) với nền trắng tinh và bảo toàn độ sắc nét công thức toán KaTeX và sơ đồ hình vẽ.
- **Tự động đính kèm Tờ Phiếu Trả Lời Trắc Nghiệm (Phiếu Làm Bài OMR) Ở Cuối:**
  + Ngay sau dòng kết thúc `— HẾT (Sinh viên không được sử dụng tài liệu) —`, hệ thống tự động áp dụng `page-break-before: always` để in sang trang mới/mặt sau độc lập.
  + Thiết kế phiếu OMR chuẩn Khảo thí UTH gồm:
    * Header chính thức: ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM, KHOA CNTT, CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM.
    * Tiêu đề: PHIẾU TRẢ LỜI TRẮC NGHIỆM (DÀNH CHO THÍ SINH — CHUẨN MÁY CHẤM OMR).
    * Khung thông tin Thí sinh: Họ và tên, Ngày sinh, Lớp SV, SBD/MSSV, Phòng thi, Chữ ký.
    * Khung MÃ ĐỀ THI: Đồng bộ chính xác mã đề hoán vị hiện hành (`101`, `102`...).
    * Khung chữ ký Cán bộ coi thi 1 & 2, hướng dẫn tô chì 2B ô tròn `[A]`.
    * Lưới ô tô đáp án OMR chia 4 cột cân đối, hiển thị đầy đủ các câu hỏi tương ứng trong đề.
    * Khung chấm điểm: Điểm số, Điểm chữ và Chữ ký Cán bộ chấm thi.

### 1.3. Khắc phục Lỗi Database Schema & Phục Hồi Toàn Bộ Cụm Microservices
- Điều tra nhật ký máy chủ và phát hiện lỗi `500 Internal Server Error` tại endpoint `/api/v1/documents/documents?scope=shared` do SQLite `documents.db` thiếu các cột: `file_hash`, `author_name`, `is_shared`, `sharing_scope`.
- Viết và chạy thành công script di chuyển lược đồ `scripts/migrate_sqlite_schema.py`, bổ sung an toàn 4 cột vào bảng `documents` mà không làm mất dữ liệu.
- Đưa toàn bộ cụm 8 microservices (8000–8007) trở lại trạng thái hoạt động bình thường, 100% health-checks đạt **HTTP 200 OK**.

### 1.4. Chuẩn Hóa Ngôn Ngữ Sư Phạm Trên Toàn Giao Diện
- Rà soát và loại bỏ toàn bộ các thuật ngữ developer kỹ thuật thô (`RAG`, `Vector`, `băm`, `lát cắt`) khỏi giao diện người dùng tại `QuestionBankScreen.tsx`, `DashboardScreen.tsx`, `ImageLightboxModal.tsx`, `LoginScreen.tsx`, `RegisterScreen.tsx`.
- Chuyển đổi sang ngôn ngữ học thuật thân thiện với giảng viên: *"100% Có trích dẫn giáo trình"*, *"Độ phủ trích dẫn giáo trình"*, *"Học liệu trích xuất"*, *"Soạn đề & Giáo trình"*.

### 1.5. Kết Quả Kiểm Thử Tự Động & Đóng Gói
- **Test Suite Diễn đàn (`scripts/test_forum_endpoints.py`):** Đạt tỷ lệ tuyệt đối **10/10 PASS (100.0%)**.
- **Biên dịch Frontend Vite (`npm run build`):** 2.079 modules transformed, **0 lỗi cú pháp TypeScript**, thời gian build 9.78s.

---

## 2. Khó khăn và giải pháp

### 2.1. Khó khăn 1: Trình duyệt Chrome/Edge bị trắng trang khi in tờ đề và in lẫn các thành phần giao diện lặt vặt
- **Mô tả vấn đề:** Khi người dùng bấm nút in tờ đề thi, mã nguồn cũ cố gắng tạo một thẻ `<iframe>` ẩn có kích thước `width: 0, height: 0; border: 0` để nạp nội dung. Trên trình duyệt hiện đại (Chrome, Edge), các iframe không có diện tích renderable area sẽ bị bộ xử lý in coi là rỗng, dẫn đến cửa sổ Print Preview bị **trắng tinh**. Khi mã fallback sang `window.print()` của cửa sổ chính, toàn bộ thanh Sidebar, TopHeader, ô tìm kiếm và các nút thao tác đều bị in dính vào tờ giấy thi. Đồng thời, tờ đề in ra bị thiếu tờ phiếu tô đáp án OMR ở trang cuối.
- **Giải pháp:** 
  1. Loại bỏ triệt để việc dùng iframe ẩn. Chuyển sang cơ chế Native Print Isolation: Khi người dùng bấm in, tự động thêm class `quizgen-printing-exam` vào `document.body`.
  2. Bổ sung các quy tắc `@media print` toàn cục trong `src/index.css`: Thiết lập ẩn triệt để 100% các thành phần lặt vặt (`nav, aside, header, footer, button, .no-print, input, #quanta-copilot-container, .toast, .sidebar, .top-header`).
  3. Định vị `#printable-exam-paper` ở vị trí tuyệt đối (0, 0) chiếm 100% khổ giấy A4 Portrait.
  4. Bổ sung trực tiếp khối **Tờ Phiếu Trả Lời Trắc Nghiệm OMR** ngay sau câu hỏi cuối cùng kèm thuộc tính ngắt trang bắt buộc `page-break-before: always; break-before: page;`. Nhờ vậy, khi in, đề thi được in trước và phiếu làm bài OMR luôn tự động được đẩy sang trang tiếp theo một cách chuyên nghiệp.

### 2.2. Khó khăn 2: Lỗi SQLite OperationalError (no such column: documents.file_hash) làm tê liệt Document Service
- **Mô tả vấn đề:** Sau khi bổ sung tính năng chống trùng lặp tài liệu SHA-256 [SCRUM-99], mô hình `DocumentDB` trong SQLAlchemy đã thêm cột `file_hash`. Tuy nhiên, tệp cơ sở dữ liệu SQLite `services/document-service/data/documents.db` đã được tạo từ trước. Do SQLite không tự động cập nhật cấu trúc bảng khi dùng SQLAlchemy `create_all()`, mọi yêu cầu truy vấn danh sách tài liệu từ Frontend (`/api/v1/documents/documents?scope=shared`) đều văng lỗi `500 Internal Server Error` do `no such column: documents.file_hash`, khiến người dùng thấy ứng dụng không tải được tài liệu và báo "backend không hoạt động".
- **Giải pháp:** Xây dựng script di chuyển lược đồ tự động `scripts/migrate_sqlite_schema.py`. Script sử dụng câu lệnh `PRAGMA table_info(documents)` để kiểm tra danh sách cột thực tế trong tệp SQLite, sau đó thực thi các lệnh `ALTER TABLE documents ADD COLUMN` an toàn để bổ sung 4 cột còn thiếu: `file_hash`, `author_name`, `is_shared`, và `sharing_scope`. Sau khi chạy script, kiểm thử lại toàn bộ 10 endpoint qua API Gateway đều phản hồi mã **HTTP 200 OK**.

### 2.3. Khó khăn 3: Hình ảnh đính kèm bài viết trên diễn đàn bị cắt xén (clipping) do chiều cao cố định
- **Mô tả vấn đề:** Trên màn hình Diễn Đàn Học Thuật, khung hiển thị ảnh đính kèm được thiết lập lớp CSS `max-h-96` (chiều cao cố định 384px) kèm `object-cover`. Khi người dùng tải lên các hình ảnh có tỷ lệ khung hình khổ dọc (chẳng hạn như file CV, lý lịch cá nhân, trang tài liệu A4 hoặc sơ đồ cây), thuật toán `object-cover` tự động phóng to và cắt xén mất toàn bộ phần đầu và phần chân của hình ảnh, làm mất nội dung văn bản quan trọng.
- **Giải pháp:** Thay thế toàn bộ cụm CSS giới hạn cũ bằng `w-full h-auto object-contain max-h-[85vh]` đặt trong khung chứa nền mờ nhẹ `bg-slate-50/70`. Cơ chế này cho phép hình ảnh giữ nguyên 100% tỷ lệ khung hình tự nhiên (natural aspect ratio), tự động co giãn theo chiều ngang của bài viết và hiển thị đầy đủ từ đầu đến chân của ảnh mà không bị cắt bất kỳ góc nào; đồng thời bổ sung khay xem trước (Thumbnail Tray) trong khung soạn thảo để người dùng kiểm tra trước khi đăng.

---

## 3. Minh chứng Git kèm 2 ảnh minh chứng

### 3.1. Danh sách Cam kết Git (Git Commits) trên nhánh `feature/upload-from-nguyentann-20261030`
1. **Commit `70107bd`**: `[SCRUM-106] feat: hoan thien nang cap dien dan hoc thuat, xoa sach du lieu mau, bo sung backend persistence va chuan hoa thuat ngu su pham tren toan giao dien`
2. **Commit `a3559b8`**: `fix(forum): display full post images with natural aspect ratio without cropping`
3. **Commit `48bcbef`**: `fix(exam-print): fix direct exam paper printing, hide UI clutter, and attach OMR answer sheet at the end`
4. **Commit `76312b1`**: `fix(db): add missing schema columns to documents.db (file_hash, author_name, is_shared, sharing_scope)`

### 3.2. Ảnh minh chứng 1: Kiến trúc Diễn Đàn Học Thuật & Hệ Thống In Tờ Đề Kèm Phiếu OMR Chuẩn Khảo Thí
*(Minh chứng sơ đồ kiến trúc lưu trữ tập trung diễn đàn, 10 API endpoints, cơ chế Native Print Isolation ẩn UI lặt vặt và phiếu làm bài trắc nghiệm OMR)*

![Kiến trúc Diễn Đàn Học Thuật & Hệ Thống In Tờ Đề Kèm Phiếu OMR](minh_chung_nang_cap_dien_dan_va_in_de_18112026.png)

### 3.3. Ảnh minh chứng 2: Kết Quả Kiểm Thử Tự Động 10/10 Endpoints & Khắc Phục Schema Database
*(Minh chứng kết quả chạy test suite test_forum_endpoints.py đạt 100%, kết quả migration SQLite schema thành công và kiểm tra sức khỏe 10 endpoint core qua API Gateway đạt 200 OK)*

![Kết Quả Kiểm Thử Tự Động & Sửa Lỗi Schema Database](minh_chung_kiem_thu_va_migration_db_18112026.png)
