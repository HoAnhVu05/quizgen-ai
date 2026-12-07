# Cẩm Nang Sử Dụng Dành Cho Giảng Viên & Trưởng Bộ Môn — QuizGen AI

> **Địa chỉ truy cập:** `https://quizgenai.hoanhvu.id.vn`  
> **Hỗ trợ kỹ thuật:** Mục **Hỗ trợ** trên thanh tiêu đề hoặc SĐT/Zalo `0364591363` (`vuha3608@ut.edu.vn`).

---

## 1. Đăng nhập & Thiết lập Tài khoản Lần đầu

1. **Đăng nhập Email / Google OAuth:** Mở web → nhập Email/Mật khẩu học thuật hoặc bấm **`Đăng nhập bằng Google`**.
   - Nếu đăng nhập Google lần đầu tiên, hoàn tất popup xác nhận **Họ tên & Khoa/Bộ môn** (`Nhấn Đảo tên nếu ngược thứ tự Họ-Tên`).
   - Quên mật khẩu: Bấm **`Quên mật khẩu?`** → nhập Email đã đăng ký → lấy mã **OTP 6 số** trong hòm thư để đặt mật khẩu mới.
2. **Xem Gói cước & Hồ sơ:** Ở góc dưới menu trái bấm tên tài khoản (hoặc icon **Vương miện**) để xem thông tin trường/khoa, đổi ảnh đại diện, xem hạn mức Token AI và lịch sử gói.

---

## 2. Quy trình Tạo Đề Thi 4 Bước Từ Giáo Trình Gốc

### Bước 1: Tải Giáo trình & Quản lý Kho Tài liệu (`Kho Giáo trình`)
1. Trên menu trái chọn **`Bước 1: Kho Giáo trình`** (hoặc bấm nút **`Tải giáo trình mới`** ở Trang chủ).
2. Kéo thả file **PDF hoặc DOCX** (gói `FREE`: `≤ 10MB`, tối đa `3` file; gói `PRO`: `≤ 50MB`, không giới hạn file).
   - Hệ thống tự tách chương mục lục và chỉ mục hóa vector RAG; nếu file bị trùng với sách đã có, popup **Cảnh báo trùng lặp** sẽ hiện ra giúp tránh tốn dung lượng.
3. Trong tab **`Thư viện chung`**: Có thể tìm giáo trình đồng nghiệp chia sẻ, bấm icon Con mắt để xem mục lục/file gốc. Với tài khoản **Trưởng Bộ môn (`HOD`)**, có nút **`Đóng dấu thẩm định Bộ môn`** trên thẻ giáo trình.

### Bước 2: Cấu hình Ma trận Đề & Sinh Câu hỏi AI (`Sinh câu hỏi AI`)
1. Menu trái chọn **`Bước 2: Sinh câu hỏi AI`** → bấm chọn giáo trình nguồn từ Kho.
2. Chọn **Chuyên ngành khảo thí**, số lượng câu và tỷ trọng **4 cấp độ tư duy Bloom** (*Nhận biết, Thông hiểu, Vận dụng, Phân tích*).
   - Cần đề nhiều phần hỗn hợp (*Trắc nghiệm + Tự luận + Điền khuyết + Đúng/Sai*): bấm **`Cấu hình Ma trận / Blueprint nhiều phần`**.
3. Bấm **`Bắt đầu Sinh câu hỏi AI`** và chờ `5–30` giây (với đợt lớn có thể mở lại sau trong **`Lịch sử sinh AI`**).

### Bước 3: Đối soát Minh chứng Gốc & Biên tập Đa phương thức (`Kiểm duyệt & Đối soát`)
1. Màn hình chia đôi (**Split-View**): Cột trái hiển thị từng câu hỏi AI vừa sinh, cột phải hiển thị **đoạn văn bản trích trực tiếp từ trang sách giáo trình gốc** để giảng viên kiểm chứng chống sai kiến thức.
2. Bấm **`Sửa`** trên một câu hỏi để:
   - Chèn công thức Toán/Lý/Hóa bằng **Thanh công thức `LaTeX`**.
   - Bấm **`Đính kèm ảnh`** → chọn **`Cắt hình từ giáo trình PDF (PDF Snipper)`** để cắt trực tiếp hình vẽ/bảng biểu từ trang giáo trình, **HOẶC** chọn **`Vẽ sơ đồ Studio`** (hỗ trợ **Desmos, GeoGebra, Draw.io, Circuit, MolView** hoặc nhấn `Ctrl+V` dán ảnh clipboard).
3. Bấm **`Duyệt`** các câu đạt chuẩn (hoặc **`Sinh lại`** nếu muốn AI viết lại câu khác).

### Bước 4: Đóng gói Tờ Đề A4, Đảo Mã Đề & Xuất Bản (`Ngân hàng đề & Xuất file`)
1. Vào **`Bước 4`** → qua tab **`Kho câu hỏi`** chọn các câu muốn đưa vào đề (hoặc bấm **`Kho Đề Đã Sinh`** ở góc phải để mở lại đề cũ).
2. Chọn số lượng **Mã đề đảo (`Fisher-Yates`)** (`FREE`: tối đa `2` mã; `PRO`: tối đa `8` mã, ví dụ `101–108`).
3. Xem trước ở các tab: **`Xem tờ đề A4 & OMR`** (kiểm tra cả tờ đề lẫn phiếu tô trắc nghiệm OMR), **`Ma trận & Chuẩn Bloom`**, **`Bảng đáp án`**.
4. Bấm nút xuất bản tương ứng: **Word (`.docx`)**, **PDF (`.pdf`)**, **Gói tổng hợp (`.zip`)**, hoặc **QTI 2.1 XML** (chọn gói `PRO` để nhập thẳng vào Canvas / Moodle).

---

## 3. Hội nhóm Q-Group, Gọi Huddle & Diễn đàn Học thuật

1. **Q-Group:** Menu trái → **`Hội nhóm Q-Group`** → kết bạn 1-1 với đồng nghiệp hoặc tạo/vào nhóm bằng mã mời (`+`). Ngay trong khung chat có nút **đính kèm Giáo trình** hoặc **Bộ đề thi**, nút **Tóm tắt hội thoại AI**, **Kho Ảnh/File/Link**, và nút **`Huddle`** gọi thoại trực tiếp không cần cài app ngoài (có thanh nổi thu nhỏ khi chuyển tab).
2. **Diễn đàn Học thuật:** Menu trái → **`Diễn đàn Học thuật`** → đăng bài hỏi đáp/chia sẻ học liệu, bình luận, thả cảm xúc và bấm **`Chia sẻ`** đẩy bài thảo luận thẳng sang nhóm Q-Group.

---

## 4. Sử dụng Trợ lý Ảo Quanta AI Copilot & Nâng cấp Gói PRO

- **Quanta Copilot:** Bấm nút tròn xanh ngọc **`Quanta AI`** ở góc dưới bên phải mọi màn hình. Bạn có thể hỏi đáp nội dung chuyên môn, nhờ kiểm tra công thức, hoặc gõ yêu cầu thao tác nhanh (*"Mở giúp tôi Bước 2"*, *"Đưa tôi sang mục hỗ trợ"*).
- **Nâng cấp gói PRO (VietQR / PayOS):** Trên thanh tiêu đề bấm **`Nâng cấp`** → chọn gói **`PRO_MONTH`** hoặc **`PRO_YEAR`** → quét mã **VietQR** bằng app ngân hàng giữ nguyên **nội dung chuyển khoản `QUIZGEN ...`**. Hệ thống tự động đối soát nâng hạng trong vòng `5–30` giây và gửi email xác nhận.
