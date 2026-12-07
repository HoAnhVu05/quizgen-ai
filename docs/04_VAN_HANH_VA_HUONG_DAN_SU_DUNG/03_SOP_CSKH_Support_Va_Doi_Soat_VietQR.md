# SOP CSKH, Xử Lý Ticket & Đối Soát Thanh Toán VietQR — QuizGen AI

> **Mục đích:** Quy trình chuẩn (Standard Operating Procedure) cho đội ngũ vận hành tiếp nhận phiếu hỗ trợ (`support-service`) và xử lý sự cố chuyển khoản VietQR / PayOS (`payment-service`).  
> **Đầu mối Tiếp nhận:** Hệ thống Ticket trong web + Email hệ thống + Hotline/Zalo khẩn cấp: **`0364591363`** (**Hồ Anh Vũ**, `vuha3608@ut.edu.vn`).

---

## 1. Cam kết Thời gian Phản hồi & Xử lý (SLA Standard)

*(Áp dụng chuẩn cho giai đoạn Pilot mở rộng & Thương mại hóa chính thức)*:

| Mức độ ưu tiên (`priority`) | Định nghĩa tình huống thực tế | Thời gian Phản hồi Lần đầu (FRT) | Thời gian Xử lý Dứt điểm (MTTR) |
| :---: | :--- | :---: | :---: |
| **`urgent` (Khẩn cấp)** | Đã trừ tiền VietQR quá 5 phút chưa nâng gói; không đăng nhập được hoặc không xuất được đề sát giờ thi; sập hệ thống diện rộng | **`≤ 2 giờ`** *(giờ hành chính)* / **`≤ 4 giờ`** *(ngoài giờ)* | **`≤ 12 giờ`** |
| **`high` (Cao)** | Lỗi upload/OCR giáo trình, lỗi Sinh câu hỏi AI đứng tiến trình, lỗi mất hiển thị hình ảnh hoặc công thức LaTeX | **`≤ 4 giờ`** | **`≤ 24 giờ`** |
| **`medium` (Trung bình)** | Hỏi hướng dẫn xuất QTI 2.1 lên Canvas/Moodle, lỗi hiển thị nhẹ trên thiết bị, yêu cầu đổi thông tin Khoa/Trường | **`≤ 24 giờ`** | **`≤ 48 giờ`** |
| **`low` (Thấp)** | Đề xuất tính năng mới, góp ý giao diện | **`≤ 24 giờ`** | **`≤ 72 giờ`** *(đưa vào Backlog)* |

---

## 2. Quy trình 4 Bước Xử lý Phiếu Hỗ trợ (`support-service`)

1. **Tiếp nhận & Phân loại (Bước 1):** Admin vào tab **`Hỗ trợ kỹ thuật`** kiểm tra phiếu trạng thái `Mới` (ưu tiên lọc `urgent` / `high` đầu ca sáng `08:30` và đầu ca chiều `14:00`).
2. **Kiểm tra chéo kỹ thuật (Bước 2):**
   - Nếu là lỗi UI/chức năng: kiểm tra ảnh đính kèm trong ticket + URL/tên tài khoản → tra trạng thái 9 service qua nút **`Sức khỏe`** trên Header Admin.
   - Nếu là lỗi câu hỏi AI / hết token: kiểm tra tab *Token AI* trong **Hồ sơ 360° User** và kiểm tra Quota API key Gemini.
3. **Phản hồi & Giải quyết (Bước 3):** Dùng ô soạn phản hồi (có thể bấm **`Gợi ý trả lời AI`** làm bản nháp, bắt buộc kiểm tra lại văn phong lịch sự & thông tin chính xác trước khi gửi), chuyển trạng thái sang **`Đang xử lý`** hoặc **`Đã giải quyết`**.
4. **Đóng phiếu & Thu thập CSAT (Bước 4):** Nhắc giảng viên bấm đánh giá mức độ hài lòng (1–5 sao) ngay trong khung phiếu; với ticket `urgent` phát sinh do lỗi thật từ code, ghi nhận mã lỗi chuyển nhóm kỹ thuật vá ở sprint gần nhất.

---

## 3. Quy trình Đối soát & Xử lý Ngoại lệ Thanh toán VietQR / PayOS

Hệ thống hỗ trợ cơ chế thanh toán tự động qua PayOS Open Banking + MB Bank (`BANK_ID = 970422`) kèm khóa chống trùng Webhook (`webhook_idempotency_logs`). Khi phát sinh sự cố, xử lý theo đúng bảng sau:

| Tình huống ngoại lệ | Nguyên nhân phổ biến | Thao tác chuẩn của Admin |
| :--- | :--- | :--- |
| **1. Khách báo đã chuyển khoản thành công nhưng Web chưa lên gói (`Pending`)** | Webhook PayOS bị trễ hoặc người dùng tắt trình duyệt trước khi polling `auto-detect` hoàn tất | 1. Mở lịch sử biến động số dư MB Bank / Dashboard PayOS đối chiếu **đúng số tiền + nội dung `QUIZGEN <MÃ_ĐƠN>`**.<br>2. Vào Admin → **`Gói cước & Doanh thu`** → tìm đúng đơn hàng → bấm **`Duyệt nâng cấp`** (`/admin/orders/{order_id}/approve`).<br>3. Hệ thống tự kích hoạt gói và gửi email hóa đơn cho khách. |
| **2. Khách gõ sai hoặc xóa mất mã nội dung chuyển khoản `QUIZGEN ...`** | Ngân hàng tự đổi nội dung hoặc khách tự nhập chữ khác (vd: *"chuyen tien quizgen"*) | 1. Yêu cầu khách chụp biên lai chuyển khoản ngân hàng (có mã giao dịch/thời gian chính xác đến từng giây).<br>2. Đối chiếu khớp tiền đã vào MB Bank → dùng nút **`Duyệt nâng cấp`** đơn tương ứng hoặc **`Cấp gói thủ công`** + ghi chú rõ mã giao dịch ngân hàng vào Audit Log. |
| **3. Khách chuyển nhầm 2 lần cùng 1 gói (Trùng đơn)** | Mạng lag bấm tạo 2 mã QR hoặc quét lại QR cũ | 1. Xác nhận 2 giao dịch đều đã ghi có trên MB Bank.<br>2. Liên hệ khách theo SĐT/Email để chọn: *(a)* **Cộng dồn thời hạn sử dụng gấp đôi**, hoặc *(b)* **Hoàn lại 100% số tiền giao dịch dư** về đúng STK đã chuyển trong vòng **24–48 giờ làm việc**. |
| **4. Khách yêu cầu hoàn tiền / hủy gói sau khi mua** | Áp dụng khi đang ở **Chế độ Thương mại (`production`)** | Kiểm tra điều kiện hoàn gói trong vòng **7 ngày** & tỷ lệ token đã tiêu thụ **`≤ 15%`** theo [`03_Chinh_Sach_Thanh_Toan_Va_Hoan_Huy.md`](../05_PHAP_LY_VA_TUAN_THU/03_Chinh_Sach_Thanh_Toan_Va_Hoan_Huy.md) trước khi trình Trưởng nhóm xác nhận chuyển hoàn. |
