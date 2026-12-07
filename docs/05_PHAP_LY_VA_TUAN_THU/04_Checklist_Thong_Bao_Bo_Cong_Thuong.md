# Checklist Pháp Nhân, Hóa Đơn & Thông Báo Bộ Công Thương (`online.gov.vn`)

> **Mục đích:** Chuẩn bị đầy đủ các bước pháp lý bắt buộc theo pháp luật Việt Nam **TRƯỚC KHI Admin bấm nút chuyển từ Chế độ Chạy thử (`Pilot / Học tập HKDN`) sang Chế độ Thương mại Thu tiền Công khai (`Production`)**.  
> **Cơ sở tham chiếu:** Nghị định 52/2013/NĐ-CP & Nghị định 85/2021/NĐ-CP về Thương mại điện tử; Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15.

---

## 1. Phân định Hai Trạng thái Pháp lý

| Giai đoạn | Mô tả hoạt động | Nghĩa vụ Thủ tục Nhà nước |
| :--- | :--- | :--- |
| **Hiện tại: Pilot HKDN & Lớp học (`≤ 50` người)** | Thuyết trình đánh giá môn học, chạy thử nội bộ và kiểm thử VietQR mức phí tượng trưng (`2k/5k`) trên đối tượng giới hạn | Chưa kinh doanh thương mại đại chúng; vẫn hiển thị rõ nhãn **Beta/Thử nghiệm** & liên hệ đầu mối dự án |
| **Go-Live Thương mại hóa Công khai** | Mở bán công khai gói `PRO_MONTH` (`79k`), `PRO_YEAR` (`590k`), `ENTERPRISE` (`4.99M`) trên `quizgenai.hoanhvu.id.vn` | **BẮT BUỘC** hoàn tất đủ 4 cổng checklist dưới đây trước khi mở cổng thu tiền thật |

---

## 2. Checklist 4 Cổng Tuân thủ Trước Ngày Go-Live

### Cổng 1 — Pháp nhân / Hộ Kinh doanh & Tài khoản Thu tiền
- [ ] Đăng ký **Hộ Kinh doanh cá thể** (ngành nghề phần mềm / cung cấp dịch vụ CNTT & EdTech) **HOẶC** thành lập **Công ty TNHH / Cổ phần** (nếu định hướng ký hợp đồng B2B quy mô lớn với nhiều Trường ĐH).
- [ ] Mở **Tài khoản ngân hàng đứng tên Hộ Kinh doanh / Doanh nghiệp** gắn vào cổng PayOS (thay cho STK cá nhân dùng trong giai đoạn test HKDN).
- [ ] Đăng ký **Mã số thuế** & kích hoạt phần mềm **Hóa đơn điện tử (VNPT / MISA / Viettel S-Invoice)** để xuất hóa đơn GTGT cho cả giảng viên yêu cầu và các hợp đồng Khoa/Bộ môn `ENTERPRISE`.

### Cổng 2 — Thông báo Website TMĐT Bán hàng (`online.gov.vn`)
Do QuizGen AI tự bán các gói dịch vụ phần mềm trực tiếp trên website riêng (`quizgenai.hoanhvu.id.vn`), website thuộc diện **Website Thương mại điện tử Bán hàng** (thủ tục **Thông báo** đơn giản hơn Sàn TMĐT):
- [ ] Chuẩn bị hồ sơ gồm: Giấy chứng nhận ĐKKD / Hộ kinh doanh, CCCD người đại diện, thông tin tên miền `.id.vn` chính chủ.
- [ ] Tạo tài khoản doanh nghiệp/HKD tại Cổng thông tin Quản lý Hoạt động Thương mại Điện tử Bộ Công Thương: **`https://online.gov.vn`**.
- [ ] Khai báo hồ sơ **Thông báo Website TMĐT bán hàng**, đính kèm giấy tờ hợp lệ.
- [ ] Sau khi Bộ Công Thương duyệt (~3–7 ngày làm việc nếu hồ sơ chuẩn), gắn **Logo/Huy hiệu "Đã thông báo Bộ Công Thương"** trỏ về link xác nhận chính thức ở Footer website.

### Cổng 3 — Công khai Minh bạch 5 Thông tin Bắt buộc trên Footer Website
Trước khi submit `online.gov.vn`, kiểm tra Footer trang chủ & màn hình Đăng nhập/Bảng giá đã hiển thị đủ và bấm mở được các trang:
- [ ] Thông tin chủ sở hữu website: Tên Đơn vị/HKD/Công ty, Mã số thuế, Địa chỉ, Email (`vuha3608@ut.edu.vn`), SĐT (`0364591363`).
- [ ] **Điều khoản sử dụng** ([`01_Dieu_Khoan_Su_Dung_Terms_Of_Service.md`](./01_Dieu_Khoan_Su_Dung_Terms_Of_Service.md)).
- [ ] **Chính sách bảo mật dữ liệu cá nhân** theo Luật 91/2025/QH15 ([`02_Chinh_Sach_Bao_Mat_Luat_91_2025.md`](./02_Chinh_Sach_Bao_Mat_Luat_91_2025.md)).
- [ ] **Chính sách thanh toán, gia hạn & hoàn hủy** ([`03_Chinh_Sach_Thanh_Toan_Va_Hoan_Huy.md`](./03_Chinh_Sach_Thanh_Toan_Va_Hoan_Huy.md)).
- [ ] Bảng giá công khai rõ đơn vị tiền tệ (`VNĐ`), đã bao gồm hoặc ghi chú rõ thuế VAT & tổng thanh toán cuối cùng trước khi quét QR.

### Cổng 4 — Sẵn sàng Hạ tầng Thương mại (Chuyển từ Free Tier sang Paid)
- [ ] Nạp key **Gemini API trả phí** (`GEMINI_API_KEYS`) tránh lỗi giới hạn lượt phút khi khách đã trả tiền.
- [ ] Tắt lịch ngủ ban đêm trên Azure VM (chuyển vận hành 24/7) + thiết lập **LiveKit** & **Email Transactional** gói phù hợp lưu lượng.
- [ ] Bấm nút Admin **Chuyển Chế độ Thương mại (`production`)** để tự động cập nhật giá gói `79k / 590k / 4.99M`.
