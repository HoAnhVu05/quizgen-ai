# Chính Sách Bảo Vệ Dữ Liệu Cá Nhân (Privacy Policy) — QuizGen AI

> **Cơ sở pháp lý tham chiếu:** **Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15** (có hiệu lực thi hành từ **01/01/2026**) và các quy định an toàn thông tin mạng hiện hành tại Việt Nam *(bản dự thảo chuẩn hóa sẵn sàng công bố công khai khi Pilot mở rộng / Thương mại hóa)*.  
> **Bên Kiểm soát & Xử lý dữ liệu:** Quality One Team (QOT) — Nhóm 1 (`quizgenai.hoanhvu.id.vn`) · Đầu mối DPO/Liên hệ bảo mật: **Hồ Anh Vũ** (`vuha3608@ut.edu.vn` · `0364591363`).

---

## 1. Loại Dữ liệu Cá nhân Được Thu thập
Khi sử dụng QuizGen AI, hệ thống chỉ thu thập các nhóm dữ liệu tối thiểu cần thiết để cung cấp dịch vụ:
1. **Dữ liệu định danh & học thuật:** Họ và tên, địa chỉ Email học thuật/cá nhân, Trường Đại học, Khoa/Bộ môn, Ảnh đại diện (nếu người dùng tự tải lên), vai trò sử dụng (`lecturer`, `head_of_department`, `admin`).
2. **Dữ liệu xác thực & bảo mật:** Mật khẩu đã băm một chiều (Bcrypt), Email cá nhân nhận OTP 2FA (chỉ đối với Admin), lịch sử phiên đăng nhập, địa chỉ IP và Audit Log phục vụ chống tấn công/bảo vệ tài khoản.
3. **Dữ liệu học liệu & tương tác:** File giáo trình người dùng tự tải lên, bộ câu hỏi/đề thi, tin nhắn trao đổi trên Q-Group, bài đăng Diễn đàn, nội dung phiếu Hỗ trợ kỹ thuật.
4. **Dữ liệu giao dịch gói cước:** Mã đơn hàng, gói dịch vụ, thời gian thanh toán VietQR/PayOS *(QuizGen AI **không** lưu mật khẩu ngân hàng, số thẻ hay mã PIN thanh toán của người dùng)*.

## 2. Mục đích Xử lý Dữ liệu
- Xác thực tài khoản, bảo vệ 2 lớp 2FA và phân quyền đúng vai trò trên hệ thống.
- Vận hành các tính năng cốt lõi: bóc tách OCR giáo trình, lập chỉ mục RAG trên ChromaDB, sinh câu hỏi và trả lời Quanta AI theo ngữ cảnh, xuất đề thi A4/Word/OMR/QTI.
- Kết nối đồng nghiệp trong Hội nhóm Q-Group, gọi thoại thời gian thực LiveKit (không tự ý ghi âm cuộc gọi nếu người dùng không bật tính năng ghi âm).
- Đối soát giao dịch nâng cấp gói cước, gửi hóa đơn điện tử/email OTP và hỗ trợ kỹ thuật CSKH.
- **Cam kết không bán dữ liệu:** QuizGen AI tuyệt đối **không bán, cho thuê hoặc chia sẻ** dữ liệu cá nhân hay giáo trình riêng tư của giảng viên cho bên quảng cáo thứ ba.

## 3. Chia sẻ Dữ liệu với Bên Xử lý Thứ ba (Sub-processors) & Truyền dữ liệu
Để vận hành tính năng kỹ thuật, một phần dữ liệu tối thiểu được truyền qua kết nối mã hóa HTTPS tới các nhà cung cấp hạ tầng sau:
- **Google Gemini API:** Chỉ gửi đoạn văn bản giáo trình / câu hỏi cần AI xử lý để tạo câu hỏi hoặc trả lời Quanta Copilot. Người dùng **không nên** đưa thông tin mật hoặc dữ liệu nhạy cảm cá nhân (CCCD, bảng lương, thông tin sinh viên nhạy cảm) vào prompt AI.
- **PayOS / Ngân hàng MB Bank:** Chỉ trao đổi mã đơn hàng & số tiền để tạo mã VietQR và xác nhận giao dịch.
- **LiveKit Cloud & Gmail SMTP:** Phục vụ truyền âm thanh cuộc gọi Huddle tức thời và gửi email OTP/hóa đơn.

## 4. Thời hạn Lưu trữ & Biện pháp Bảo vệ Kỹ thuật
- **Lưu trữ:** Dữ liệu tài khoản được lưu trong suốt thời gian tài khoản hoạt động trên cụm PostgreSQL 16 đặt sau Cloudflare Zero Trust Tunnel. Nhật ký Audit Log và log giao dịch thanh toán được lưu giữ tối thiểu theo yêu cầu đối soát và quy định kế toán/pháp luật.
- **Kỹ thuật bảo vệ:** Toàn bộ lưu lượng qua HTTPS/TLS; mật khẩu băm Bcrypt; container Backend chạy **non-root (`UID 10001`)**; PostgreSQL và Redis cô lập nội bộ (`127.0.0.1`), không mở port ra Internet công cộng; sao lưu `pg_dump` tự động trước mỗi lần nâng cấp phiên bản.

## 5. Quyền của Chủ thể Dữ liệu (Theo Luật 91/2025/QH15)
Người dùng có đầy đủ các quyền sau đối với dữ liệu cá nhân của mình:
1. **Quyền được biết & truy cập:** Xem toàn bộ thông tin hồ sơ, lịch sử sử dụng token và lịch sử thanh toán ngay trong mục Hồ sơ cá nhân.
2. **Quyền chỉnh sửa:** Tự cập nhật Họ tên, Trường, Khoa/Bộ môn, Ảnh đại diện trực tiếp trên giao diện web.
3. **Quyền rút lại sự đồng ý & Yêu cầu xóa dữ liệu:** Người dùng có quyền xóa giáo trình cá nhân, hủy đăng tải bài viết, hoặc gửi phiếu hỗ trợ / email về `vuha3608@ut.edu.vn` (hoặc gọi `0364591363`) để yêu cầu **khóa/xóa tài khoản và dữ liệu liên quan** trong vòng **72 giờ làm việc** (ngoại trừ dữ liệu hóa đơn/audit bắt buộc phải giữ lại theo quy định pháp luật).
