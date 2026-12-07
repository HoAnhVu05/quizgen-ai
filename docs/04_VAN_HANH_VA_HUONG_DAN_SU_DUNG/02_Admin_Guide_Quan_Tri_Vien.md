# Cẩm Nang Quản Trị Hệ Thống Dành Cho Admin — QuizGen AI

> **Phạm vi:** Hướng dẫn vận hành hằng ngày trên **Cổng Admin (`AdminPortalScreen`)** dành cho Quản trị Khảo thi & Kỹ thuật vận hành.  
> **Bảo mật bắt buộc:** Tài khoản `admin` khi đăng nhập phải qua **Khiên 2FA OTP Email** (tối đa 3 lần nhập sai mã).

---

## 1. Đăng nhập Cổng Admin & Thanh Công cụ Header Admin

1. Tại màn hình Đăng nhập → nhập Email & Mật khẩu Admin → nhập **Email cá nhân nhận mã OTP** (Bước 1) → nhập **mã OTP 6 chữ số** (Bước 2) để mở **Cổng Admin**.
2. Dãy nút trên Header Admin góc trên bên phải cho phép truy cập nhanh:
   - **`Agent`** *(nút đen ngoài cùng bên trái)*: Mở **Secret Command** *(chức năng nội bộ cấp cao, cần mã PIN 6 số Admin / FaceID / Agent Bridge)*.
   - **`Token hệ thống`**: Mở nhanh tab quản lý hạn mức AI & xoay vòng API Key.
   - **`Sức khỏe`**: Kiểm tra tức thời tình trạng kết nối của cả **`api-gateway` + `8` services** (`8000`–`8008`).
   - **`Giao diện`**: Đổi nhanh **Chủ đề mùa** (Mặc định / Tết / ...) hoặc bật banner bảo trì từng phân hệ.
   - **`Cổng Admin / Quay lại`**: Chuyển nhanh giữa giao diện Giảng viên và Cổng Quản trị.

---

## 2. Chức năng Tại Từng Phân Hệ Trên Menu Trái Admin

| Tab Menu Trái | Tác vụ Quản trị Thường xuyên | Lưu ý An toàn Dữ liệu |
| :--- | :--- | :--- |
| **`Tổng quan`** | Xem KPIs theo mốc thời gian (*Hôm nay / 7 ngày / 30 ngày / Tất cả*), biểu đồ xu hướng, bấm trực tiếp vào 6 thẻ chỉ số để nhảy tới tab chi tiết, xem **Giám sát Pipeline** & **Nhật ký Audit Log** | Có nút xuất CSV Audit Log; không xóa Audit Log trên Production trừ khi bảo trì có biên bản |
| **`Người dùng & Phân quyền`** | Tìm kiếm/lọc user (*Hoạt động / Đang khóa / Thùng rác*); bấm **`+ Thêm tài khoản`** hoặc **`Nhập từ Excel`** cho cả Khoa; bấm icon Con mắt mở **Hồ sơ 360°** (xem tab *Quyền hạn*, *Token AI*, thu hồi phiên đăng nhập); mở **Ma trận RBAC** | Khi thử nghiệm Khóa/Xóa mềm, chọn tài khoản test; thao tác Khôi phục giữ nguyên toàn bộ sách/đề của user |
| **`Gói cước & Doanh thu`** | Xem doanh thu theo gói, tạo/sửa/xóa gói cước, quản lý **Voucher giảm giá**, xuất bảng kê **VAT**, xem danh sách đơn hàng **`Chờ duyệt`** để bấm **`Duyệt nâng cấp`** hoặc **`Từ chối`**, và **`Cấp gói thủ công`** khi hỗ trợ ngoại lệ | **Đối chiếu kỹ sao kê MB Bank / PayOS khớp mã `QUIZGEN ...` và số tiền trước khi bấm Duyệt thủ công** |
| **`Đề thi & Giáo trình`** | Giám sát chất lượng ngân hàng câu hỏi toàn hệ thống, mở **Kho Giáo trình toàn hệ thống** và **Bảng Kiểm duyệt (`Moderation`)** để duyệt hoặc ẩn tài liệu vi phạm | Không xóa vĩnh viễn giáo trình nếu đang có bộ đề thi liên kết trừ trường hợp vi phạm bản quyền nghiêm trọng |
| **`Diễn đàn & Q-Group`** | Chuyển 2 tab con **Quản lý Diễn đàn** và **Quản lý Hội nhóm Q-Group**; ẩn/xóa mềm bài viết hoặc nhóm vi phạm quy tắc học thuật | Xóa mềm trước để có thể khôi phục nếu khiếu nại đúng |
| **`Hỗ trợ kỹ thuật`** | Lọc phiếu theo trạng thái (*Tất cả / Mới / Đang xử lý / Đã đóng*), xem ảnh lỗi đính kèm, bấm **`Gợi ý trả lời AI`** (`/ai/auto-suggest`), trả lời & cập nhật trạng thái phiếu để **đo SLA & CSAT** | Tuân thủ đúng SLA thời gian phản hồi tại [`03_SOP_CSKH_Support_Va_Doi_Soat_VietQR.md`](./03_SOP_CSKH_Support_Va_Doi_Soat_VietQR.md) |
| **`Quanta AI (Góc dưới phải)`** | Bấm nút tròn **`Quanta AI Admin`** để hỏi nhanh tổng hợp số liệu vận hành hoặc nhờ điều hướng tới màn hình quản trị cần thao tác | Luôn kiểm tra lại xác nhận trước khi ra lệnh thay đổi dữ liệu hàng loạt |
