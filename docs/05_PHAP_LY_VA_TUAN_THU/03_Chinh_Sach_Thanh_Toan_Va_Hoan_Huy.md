# Chính Sách Thanh Toán, Gia Hạn & Hoàn Hủy Gói Cước — QuizGen AI

> **Phạm vi áp dụng:** Tất cả giao dịch nâng cấp gói cước (`PRO_MONTH`, `PRO_YEAR`, `ENTERPRISE`) trên nền tảng **QuizGen AI** (`https://quizgenai.hoanhvu.id.vn`).  
> **Đầu mối Hỗ trợ Thanh toán:** Ticket Hỗ trợ (`support-service`) · Email `vuha3608@ut.edu.vn` · Hotline/Zalo **`0364591363`**.

---

## 1. Hình thức Thanh toán & Xác nhận Đơn hàng
1. **Thanh toán VietQR / PayOS Open Banking:** Người dùng quét mã QR động chứa chính xác số tiền và nội dung chuyển khoản `QUIZGEN <MÃ_ĐƠN>` về tài khoản thụ hưởng chỉ định trên màn hình thanh toán.
2. **Kích hoạt Gói tự động:** Khi hệ thống nhận Webhook từ PayOS hoặc Admin đối soát thành công (`payment-service`), tài khoản được nâng hạng tức thì và hệ thống gửi Email xác nhận đơn hàng.
3. **Thanh toán theo Hợp đồng B2B (`ENTERPRISE`):** Các Khoa/Bộ môn/Trường Đại học có thể thanh toán chuyển khoản theo hợp đồng dịch vụ và nhận biên bản bàn giao/chứng từ theo thỏa thuận.

---

## 2. Phân biệt Chế độ Chạy thử (`Beta Pilot`) và Thương mại Chính thức (`Production`)

| Giai đoạn hệ thống | Mức giá hiển thị trên web | Chính sách áp dụng |
| :--- | :---: | :--- |
| **Chế độ Chạy thử (`beta_test` — hiện tại)** | Mức phí tượng trưng (`2.000đ` / `5.000đ`) để phục vụ kiểm thử VietQR thật và Demo HKDN | Giao dịch nhằm kiểm thử tính năng; không áp dụng quy trình hoàn tiền thương mại (nếu lỗi hệ thống sẽ được Admin cấp lại gói hoặc bù lượt sử dụng miễn phí) |
| **Chế độ Thương mại (`production` — mở bán chính thức)** | Giá thương mại (`79.000đ/tháng`, `590.000đ/năm`, `4.990.000đ/năm`) | Áp dụng đầy đủ quyền **Hoàn tiền 100% trong vòng `7 ngày`** và quy trình bảo vệ người dùng bên dưới |

---

## 3. Chính sách Gia hạn & Hủy gia hạn
1. QuizGen AI **không tự động trừ tiền định kỳ âm thầm** qua thẻ tín dụng (do sử dụng phương thức quét VietQR chủ động theo từng kỳ).
2. Khi gói `PRO_MONTH` (30 ngày) hoặc `PRO_YEAR` (365 ngày) hết hạn, hệ thống tự động đưa tài khoản về hạn mức gói `FREE` mà **không xóa giáo trình hay bộ đề thi đã tạo trước đó** (giảng viên vẫn xem và tải lại được dữ liệu cũ trong giới hạn hiển thị, chỉ khóa tạo mới vượt hạn mức `FREE` cho đến khi gia hạn lại).

---

## 4. Chính sách Hoàn tiền 100% Trong 7 Ngày (Chế độ Thương mại)

### 4.1. Các trường hợp được chấp thuận Hoàn tiền 100%
Người dùng được yêu cầu hoàn trả **100% giá trị gói vừa mua** trong vòng **`7 ngày` lịch** kể từ thời điểm kích hoạt gói nếu thuộc một trong các trường hợp sau:
1. **Lỗi kỹ thuật nghiêm trọng từ phía QuizGen AI:** Các tính năng cốt lõi (Upload giáo trình, Sinh câu hỏi AI, Xuất Word/PDF/QTI) gặp lỗi hệ thống liên tục quá **`48 giờ`** kể từ lúc tiếp nhận ticket mà đội ngũ kỹ thuật không khắc phục được.
2. **Giao dịch lỗi / Chuyển trùng / Sai số tiền:** Chuyển khoản hai lần cho cùng một chu kỳ gói, chuyển dư tiền, hoặc hệ thống trừ tiền nhưng không thể kích hoạt dịch vụ đúng cam kết.
3. **Không phù hợp nhu cầu sử dụng (trong 7 ngày đầu):** Giảng viên mua nhầm gói hoặc thấy công cụ chưa phù hợp môn học, **VỚI ĐIỀU KIỆN tài khoản chưa tiêu thụ quá `15%` hạn mức Token AI của gói đã mua** (tương ứng `≤ 300.000 tokens` với gói `PRO_MONTH`) — nhằm phòng ngừa hành vi lạm dụng sinh xong hàng loạt đề thi rồi yêu cầu hoàn tiền.

### 4.2. Trường hợp Không áp dụng Hoàn tiền
- Đã quá thời hạn `7 ngày` kể từ ngày kích hoạt (trừ trường hợp hệ thống ngừng hoạt động kéo dài bất khả kháng, sẽ được bồi hoàn cộng thêm ngày sử dụng gấp đôi thời gian gián đoạn).
- Tài khoản vi phạm Điều khoản sử dụng (chia sẻ tài khoản trái phép, spam tấn công, đăng nội dung vi phạm pháp luật dẫn tới bị khóa).
- Đã tiêu thụ vượt quá `15%` hạn mức Token AI hoặc đã xuất bản hàng loạt bộ đề chính thức khi không có lỗi kỹ thuật từ hệ thống.

### 4.3. Thời gian & Cách thức Hoàn tiền
- Người dùng gửi Ticket tại mục **Hỗ trợ** (chọn mức độ `urgent` hoặc gửi email về `vuha3608@ut.edu.vn` kèm mã đơn hàng `QUIZGEN ...` và biên lai chuyển khoản).
- Admin kiểm tra & xác nhận trong vòng **`24 giờ làm việc`**, thực hiện chuyển khoản hoàn lại về **đúng số tài khoản ngân hàng nguồn đã chuyển** trong vòng **`1 – 3 ngày làm việc`**.
- Với gói **`ENTERPRISE` (`4.990.000đ/năm`)**: Thực hiện nghiệm thu Pilot 14 ngày trước khi ký thanh toán; điều khoản hoàn hủy sau khi ký tuân theo Hợp đồng B2B riêng.
